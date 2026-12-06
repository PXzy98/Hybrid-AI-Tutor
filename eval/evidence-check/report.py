"""Y22: precision and recall of the evidence check, per course type, from the pairs of run.py.

Passage level:
- relevance: "passes relevance" (best window at the threshold or more) against the label `relevant`;
- support: "the check accepts the passage" (for some question unit, a window passes relevance and its
  answerability reaches the answerability threshold) against the label `answers == yes`.
Question level (what decides the route): "the check finds support", as `assess_evidence` decides it: every
question unit has a window, in any passage, that passes relevance and reaches the answerability threshold;
against "some passage answers" (label). A false "supported" lets the answer claim course support it does not have; a missed
one sends a question the course covers to the cloud.

Usage (repository root): python eval/evidence-check/report.py [--bmg <pairs file>]
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RELEVANCE = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
ANSWERABILITY = (0.5, 0.6, 0.7, 0.8, 0.9)


def unit_support(row: dict, t_rel: float, t_ans: float) -> list[bool]:
    """Per question unit: a window of this passage passes relevance and answerability."""
    return [any(r >= t_rel and a >= t_ans for r, a in zip(rs, as_))
            for rs, as_ in zip(row["relevance_units"], row["answerability_units"])]


def accepted(row: dict, t_rel: float, t_ans: float) -> bool:
    return any(unit_support(row, t_rel, t_ans))


def supported(passages: list[dict], t_rel: float, t_ans: float) -> bool:
    """assess_evidence: every unit is supported by some passage (not necessarily the same one)."""
    per = [unit_support(p, t_rel, t_ans) for p in passages]
    return all(any(u) for u in zip(*per))


def pr(pred: list[bool], gold: list[bool]) -> dict:
    tp = sum(p and g for p, g in zip(pred, gold))
    fp = sum(p and not g for p, g in zip(pred, gold))
    fn = sum(g and not p for p, g in zip(pred, gold))
    return {"precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None, "tp": tp, "fp": fp, "fn": fn}


def measure(rows: list[dict]) -> dict:
    rows = [r for r in rows if "label_relevant" in r]
    rel_gold = [r["label_relevant"] for r in rows]
    ans_gold = [r["label_answers"] == "yes" for r in rows]
    out = {"passages": len(rows), "labelled_relevant": sum(rel_gold), "labelled_answers": sum(ans_gold),
           "relevance": {}, "alt_relevance": {}, "retriever_score": {}, "support": {}, "questions": {}}
    for t in RELEVANCE:
        out["relevance"][t] = pr([r["relevance"] >= t for r in rows], rel_gold)
        if rows and "alt_relevance" in rows[0]:
            out["alt_relevance"][t] = pr([r["alt_relevance"] >= t for r in rows], rel_gold)
    for t in (0.3, 0.4, 0.5, 0.6, 0.7):
        out["retriever_score"][t] = pr([r["retriever_score"] >= t for r in rows], rel_gold)
    by_q = defaultdict(list)
    for r in rows:
        by_q[(r["pack"], r["id"])].append(r)
    q_gold = [any(p["label_answers"] == "yes" for p in ps) for ps in by_q.values()]
    out["questions_n"], out["questions_answerable"] = len(by_q), sum(q_gold)
    for tr in RELEVANCE:
        for ta in ANSWERABILITY:
            key = f"{tr}/{ta}"
            out["support"][key] = pr([accepted(r, tr, ta) for r in rows], ans_gold)
            out["questions"][key] = pr([supported(ps, tr, ta) for ps in by_q.values()], q_gold)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bmg", type=Path, default=None)
    args = parser.parse_args()
    rows = [json.loads(line) for line in (HERE / "results" / "pairs.jsonl").read_text(encoding="utf-8").splitlines()]
    if args.bmg and args.bmg.exists():
        rows += [json.loads(line) for line in args.bmg.read_text(encoding="utf-8").splitlines()]
    groups = defaultdict(list)
    for r in rows:
        groups[r["course_type"]].append(r)
    metrics = {"all": measure(rows), **{t: measure(rs) for t, rs in sorted(groups.items())}}
    (HERE / "results" / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n", encoding="utf-8")
    cur = "0.6/0.8"
    for name, m in metrics.items():
        s, q = m["support"][cur], m["questions"][cur]
        print(f"{name:<24} passages {m['passages']:>4} rel+ {m['labelled_relevant']:>4} ans+ {m['labelled_answers']:>4} | "
              f"rel@0.6 P {m['relevance'][0.6]['precision']} R {m['relevance'][0.6]['recall']} | "
              f"support P {s['precision']} R {s['recall']} | questions P {q['precision']} R {q['recall']} "
              f"({m['questions_answerable']}/{m['questions_n']})")


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
