"""X11: weak evidence with the `course` knowledge model on simulated students (E2 again).

    python eval/learner-sim/weak_x11.py [--students 200] [--interactions 40] [--content packs|legacy]

Content (`--content`):
- `packs` (default): the open course packs, with the KCs, check items and misconceptions the local model
  drafted from their material as the product does (`pack_content.py`, results/pack_content.json; the first two
  modules of each of the eight packs). One topic per module: its KCs that have at least one check item (the
  simulation quizzes every KC), at least two of them (a wrong tag needs another KC). Simulated answers depend
  only on the student's mastery, slip and guess (sim.answer), not on the item's text.
- `legacy`: the five fictional medical topics of the first E2 (`content/`), for comparison only.

Configurations, each on the same students and answers (sim.py):
- `course`: weak evidence off (the default today);
- `course+weak, before X11`: the tagging error rate of the understand step before X11 (confusion against
  every tagged KC): 1 - weak-update precision of eval/understand-tagging/courses = 0.16;
- `course+weak`: after X11 (confusion against the first KC only): 0.09;
- `course+weak+cap`: the same with at most one weak update per KC per simulated day (5 interactions).
Also `bkt` and `bkt+weak` for comparison with the first E2 run. Writes results/weak_x11.md and .json.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sim  # noqa: E402
from run import paired_diff  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.learner.content import KC, ContentStore, Item, Misconception, TopicContent  # noqa: E402

PACK_CONTENT = HERE / "results" / "pack_content.json"

NOISE_BEFORE, NOISE_AFTER = 0.16, 0.09  # eval/understand-tagging/courses/results/metrics.json
DAY = 5  # interactions per simulated day


def pack_content() -> tuple[ContentStore, dict[str, str]]:
    """The drafted content of results/pack_content.json as a ContentStore (one topic per module), and the
    course type of each topic."""
    data = json.loads(PACK_CONTENT.read_text(encoding="utf-8"))
    topics, types = [], {}
    for course in data["courses"]:
        for module in course["modules"]:
            with_items = {i["kc"] for i in course["items"]}
            kcs = [k for k in course["kcs"] if k["module"] == module["order"] and k["id"] in with_items]
            if len(kcs) < 2:
                continue
            ids = {k["id"] for k in kcs}
            topic = f"{course['pack']}/{module['order']}"
            types[topic] = course["course_type"]
            topics.append(TopicContent(
                topic=topic, name=module["title"],
                kcs=[KC(id=k["id"], name=k["name"], definition=k["definition"], difficulty=k["difficulty"],
                        prerequisites=[x for x in k["prerequisites"] if x in ids]) for k in kcs],
                items=[Item(id=i["id"], kc=i["kc"], level=i["level"], stem=i["stem"], options=i["options"],
                            answer=i["answer"], explanation=i["explanation"], status="active")
                       for i in course["items"] if i["kc"] in ids],
                misconceptions=[Misconception(id=m["id"], kc=m["kc"], statement=m["statement"],
                                              correction=m["correction"], status="active")
                                for m in course["misconceptions"] if m["kc"] in ids]))
    return ContentStore(topics), types


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--students", type=int, default=200)
    ap.add_argument("--interactions", type=int, default=40)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", type=Path, default=HERE / "results")
    ap.add_argument("--content", choices=("packs", "legacy"), default="packs")
    a = ap.parse_args()
    base = get_settings()
    content, types = pack_content() if a.content == "packs" else (sim.load_content(base), {})
    name = "weak_x11" if a.content == "packs" else "weak_x11_legacy"
    configs = [
        (sim.RunConfig("course", knowledge="course"), NOISE_AFTER),
        (sim.RunConfig("course+weak, before X11", knowledge="course", weak_evidence=True), NOISE_BEFORE),
        (sim.RunConfig("course+weak", knowledge="course", weak_evidence=True), NOISE_AFTER),
        (sim.RunConfig("course+weak+cap", knowledge="course", weak_evidence=True, weak_cap_steps=DAY),
         NOISE_AFTER),
        (sim.RunConfig("bkt"), NOISE_AFTER),
        (sim.RunConfig("bkt+weak", weak_evidence=True), NOISE_AFTER),
    ]
    out = {}
    where = ("modules of the open course packs, content drafted by the local model" if a.content == "packs"
             else "the fictional medical topics of the first E2")
    lines = [f"# X11: weak evidence with the course model (simulated students, {where})\n",
             f"{a.students} students × {a.interactions} interactions per topic, seed {a.seed}; "
             f"a day is {DAY} "
             "interactions. MAE and band accuracy against the true mastery; per-student paired difference "
             "against `course` with a 95% interval.\n"]
    for topic in sim.simulated_topics(content):
        students = sim.make_students(content, topic, a.students, a.seed)
        results = {c.name: sim.run(base, content, topic, c, students, a.interactions, noise, a.seed)
                   for c, noise in configs}
        ref = results["course"]
        out[topic] = {}
        title = f"{topic} ({types[topic]}, {len(content.kcs(topic))} KCs)" if topic in types else topic
        lines += [f"## {title}\n", "| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |",
                  "|---|---|---|---|---|"]
        for name, r in results.items():
            diff, half = paired_diff(r.mae_by_student, ref.mae_by_student)
            out[topic][name] = {"mae": round(r.mae, 4), "delta": round(diff, 4), "ci": round(half, 4),
                                "band_accuracy": round(r.band_accuracy, 4), "auc": round(r.auc, 4)}
            lines.append(f"| {name} | {r.mae:.3f} | {diff:+.3f} (± {half:.3f}) | {r.band_accuracy:.1%} | "
                         f"{r.auc:.3f} |")
        lines.append("")
        print("\n".join(lines[-len(results) - 4:]), flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{name}.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (a.out / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
