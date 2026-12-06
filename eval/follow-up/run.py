"""Y23: does a question route the same alone and as the fourth question of a conversation?

For every question of the labelled routing sets (`data/routing/seed.jsonl`, `ece_cs_questions.jsonl`,
`bme_questions.jsonl`): the capability gate of the shipped heads of its course type, once for the question
alone and once after three earlier questions of the same set (a fixed random sample: the files are sorted by
label, so the questions next to it would carry its label), embedded as the route step embeds them:

- before Y23: always with the earlier questions (`Previous student questions: ...`);
- after Y23: with them only when the question is a follow-up (`app/routing/follow_up.py`).

A flip is a question whose gate decision (passes / fails) differs from the question alone. The evidence check
needs the course index and is not simulated; the earlier questions also entered it before Y23 (`Context:`),
so the flips here are a lower bound of the route changes. No model is called.

Usage (repository root): python eval/follow-up/run.py
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.schemas import PIIResult, RouteInput  # noqa: E402
from app.routing.follow_up import is_follow_up  # noqa: E402
from app.routing.semantic import SemanticRouter  # noqa: E402

HERE = Path(__file__).resolve().parent
SETS = ["seed.jsonl", "ece_cs_questions.jsonl", "bme_questions.jsonl"]


def contextual(question: str, earlier: list[str]) -> str:
    return RouteInput(sanitized_question=question, topic="general", pii=PIIResult(sanitized_text=question),
                      passage_count=0, conversation_context="\n".join(earlier)).contextual_question


def main() -> None:
    router = SemanticRouter()
    cfg = router.cfg
    out, rows_out = {}, []
    for name in SETS:
        rows = [json.loads(line) for line in (ROOT / "data" / "routing" / name).read_text(encoding="utf-8")
                .splitlines() if line.strip()]
        rows = [r for r in rows if isinstance(r.get("question"), str)]
        counts = Counter()
        for i, r in enumerate(rows):
            q, ctype = r["question"], r.get("course_type")
            others = random.Random(i).sample([j for j in range(len(rows)) if j != i], 3)
            earlier = [rows[j]["question"] for j in others]

            def gate(text: str) -> bool:
                try:
                    vector = router.embed(text)
                except ValueError:  # the analyze step: "Encoder unavailable or input too long" -> cloud
                    counts["too_long_for_the_encoder"] += 1
                    return False
                return router.capable(router.classify(vector, cfg.default_method, ctype), cfg.threshold)

            alone = gate(q)
            before = gate(contextual(q, earlier))
            follow = is_follow_up(q, earlier)
            after = gate(contextual(q, earlier)) if follow else alone
            counts["questions"] += 1
            counts["read_as_follow_up"] += follow
            counts["flips_before"] += before != alone
            counts["flips_after"] += after != alone
            label = int(r.get("cloud_required", 0))
            counts["gate_matches_label_alone"] += alone == (label == 0)
            counts["gate_matches_label_before"] += before == (label == 0)
            counts["gate_matches_label_after"] += after == (label == 0)
            if follow or before != alone:
                rows_out.append({"set": name, "id": r.get("id"), "cloud_required": label, "alone": alone,
                                 "before": before, "after": after, "follow_up": follow, "question": q})
        out[name] = dict(counts)
        print(name, dict(counts), flush=True)
    total = {k: sum(v.get(k, 0) for v in out.values()) for k in sorted({k for v in out.values() for k in v})}
    out["all"] = total
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "metrics.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    (HERE / "results" / "changed.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows_out), encoding="utf-8")
    print("all", dict(total))


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
