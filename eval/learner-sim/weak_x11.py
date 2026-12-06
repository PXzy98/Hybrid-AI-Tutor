"""X11: weak evidence with the `course` knowledge model on simulated students (E2 again).

    python eval/learner-sim/weak_x11.py [--students 200] [--interactions 40]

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

NOISE_BEFORE, NOISE_AFTER = 0.16, 0.09  # eval/understand-tagging/courses/results/metrics.json
DAY = 5  # interactions per simulated day


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--students", type=int, default=200)
    ap.add_argument("--interactions", type=int, default=40)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", type=Path, default=HERE / "results")
    a = ap.parse_args()
    base = get_settings()
    content = sim.load_content(base)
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
    lines = ["# X11: weak evidence with the course model (simulated students)\n",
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
        lines += [f"## {topic}\n", "| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |",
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
    (a.out / "weak_x11.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (a.out / "weak_x11.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
