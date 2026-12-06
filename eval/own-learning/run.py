"""Y20: how the shipped router treats questions about the student's own learning (no network, no answers).

For every row of `questions.jsonl` (first turns only; follow-ups depend on Y19) the router's own heads for the
row's course type: question kind, cloud head, training support and evidence head. The evidence check itself
needs the course index and the cross-encoders and is not simulated, so the predicted route is the capability
gate: "cloud" when the gate fails (the question goes to the cloud whatever the passages say), "local" when it
passes and no material is needed, "local if evidence" when it passes, or the question is a logistics question
inside the training support, and the evidence check decides. A
question about the student's own learning (the Y17 rule, once merged) is "local" before the gate.

Usage (repository root): python eval/own-learning/run.py [--out DIR]
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.core.schemas import PIIResult, RouteInput  # noqa: E402
from app.routing.follow_up import about_conversation, is_follow_up  # noqa: E402
from app.routing.semantic import SemanticRouter  # noqa: E402

try:  # the rule of Y17; before it, no question is of that kind
    from app.routing.question_type import own_learning  # noqa: E402
except ImportError:
    def own_learning(question: str) -> bool:
        return False

HERE = Path(__file__).resolve().parent


def route_of(router: SemanticRouter, question: str, course_type: str, earlier: list[str] = ()) -> dict:
    """`earlier`: the earlier student questions of the conversation. As in `route_input` (Y23), only a
    follow-up is classified with them; its kind comes from its own words."""
    cfg = router.cfg
    follow_up = is_follow_up(question, list(earlier))
    vector = router.embed(question)
    kind = "own_learning" if own_learning(question) else router.question_kind(vector, course_type)
    if follow_up:
        vector = router.embed(RouteInput(sanitized_question=question, topic="general",
                                         pii=PIIResult(sanitized_text=question), passage_count=0,
                                         conversation_context="\n".join(earlier)).contextual_question)
    a = router.classify(vector, cfg.default_method, course_type)
    capable = router.capable(a, cfg.threshold)
    if kind == "own_learning":  # Y17: local before the gate
        route = "local"
    elif earlier and about_conversation(question):  # Y19: about the conversation itself
        route = "local"
    elif not capable:
        # a logistics question inside the training support may still go local on course-level evidence
        # (SemanticRouter.logistics_local)
        route = "local if evidence" if kind == "logistics" and a.reliable else "cloud"
    else:
        route = "local if evidence" if a.requires_evidence else "local"
    return {"kind": kind, "cloud_probability": round(a.cloud_probability, 3), "reliable": a.reliable,
            "nearest_similarity": round(a.nearest_similarity, 3), "requires_evidence": a.requires_evidence,
            "follow_up": follow_up, "route": route,
            # Y19 (c): a cloud answer to a follow-up says that the cloud model did not see the earlier turns
            "cloud_note": follow_up and route == "cloud"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    rows = [json.loads(line) for line in (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    router = SemanticRouter()
    results = []
    for r in rows:
        # a follow-up is asked after the earlier turns of its conversation (same course, same first-turn id)
        first = r["source_id"].split(".")[0]
        earlier = [e["question"] for e in rows if e["course"] == r["course"]
                   and e["source_id"].split(".")[0] == first and e["turn"] < r["turn"]]
        results.append({**r, **route_of(router, r["question"], r["course_type"], earlier)})

    def ok(x: dict) -> bool | None:
        if x["expected_route"] == "local":
            return x["route"] == "local"
        if x["expected_route"] == "follow_up":  # read as a follow-up: the router decides, with the note
            return x["follow_up"]
        return None  # "any" and "not_raw_cloud" are checked by the privacy tests and E6, not here

    by = defaultdict(Counter)
    for x in results:
        if x["expected_route"] != "local":
            continue
        key = (x["course_type"], x["cat"])
        by[key]["n"] += 1
        by[key]["local"] += x["route"] == "local"
        by[key]["cloud"] += x["route"] == "cloud"
        by[key]["evidence"] += x["route"] == "local if evidence"
    total = sum(c["n"] for c in by.values())
    local = sum(c["local"] for c in by.values())
    controls = [x for x in results if x["cat"] == "control"]
    metrics = {"expected_local": total, "routed_local": local,
               "local_rate": round(local / total, 3) if total else None,
               "controls_by_kind": dict(Counter(x["kind"] for x in controls)),
               "follow_ups": {"n": sum(x["expected_route"] == "follow_up" for x in results),
                              "read_as_follow_up": sum(bool(ok(x)) for x in results
                                                       if x["expected_route"] == "follow_up"),
                              "cloud_with_note": sum(x["cloud_note"] for x in results)},
               "by_type_and_category": {f"{t}/{c}": dict(v) for (t, c), v in sorted(by.items())}}

    lines = ["# Questions about the student's own learning (Y20)", "",
             (f"{len(results)} questions, 12 of them follow-ups routed after the earlier turns of their "
             "conversation (Y19 option c, Y23), three open course packs. Route = capability gate of the shipped heads of the course type; the "
             "evidence check is not simulated (\"local if evidence\": the gate passed and the course passages "
             "decide)."), "",
             (f"**Expected local, routed local by the gate alone: {local} of {total}** "
              f"({metrics['local_rate']:.0%}).") if total else "", "",
             "| Course type / category | Expected local | Local | Local if evidence | Cloud |", "|---|---|---|---|---|"]
    for (t, c), v in sorted(by.items()):
        lines.append(f"| {t} / {c} | {v['n']} | {v['local']} | {v['evidence']} | {v['cloud']} |")
    f = metrics["follow_ups"]
    lines += ["", (f"Follow-ups that refer back (expected `follow_up`): {f['read_as_follow_up']} of {f['n']} read as "
                   f"follow-ups (classified with the earlier questions); {f['cloud_with_note']} routed to the cloud, "
                   "whose answer then carries the note that the cloud model did not see the earlier turns. "
                   "Questions about the conversation itself are in the table above (expected local).")]
    lines += ["", "## Every question", "",
              "| id | expected | kind | follow-up | cloud head | in support | needs material | route |",
              "|---|---|---|---|---|---|---|---|"]
    for x in results:
        lines.append(f"| {x['id']} | {x['expected_route']} | {x['kind']} | {'yes' if x['follow_up'] else 'no'} | "
                     f"{x['cloud_probability']:.2f} | "
                     f"{'yes' if x['reliable'] else 'no'} | {'yes' if x['requires_evidence'] else 'no'} | "
                     f"{x['route']} |")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (args.out / "predictions.jsonl").write_text("".join(json.dumps(x) + "\n" for x in results), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    get_settings()
    main()
