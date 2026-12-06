"""G1-98: how well does the grounding checker warn on answers with claims that are in no source?

Input: the answers of the M1/M2 measurement (`eval/answer-grounding/m1_m2.py`, `results/<label>.json`): the
logistics questions and the questions the material does not cover, for the eight open course packs, answered
by the local vLLM and labelled by the local judge (`invented`: a course-specific detail that is in neither the
passages nor the question). The passages are retrieved again with the same harness and k (retrieval is
deterministic), and the checker runs as in the app, before and after G1-98, and each of its parts on its own:

- recall: share of the answers the judge labels `invented` that the checker warns on;
- false warnings: share of the other answers that it warns on.

A rule for course details ("lecture 21", "November 10", "5 pm") in no source was tried as well: on these
answers it added no warning on an invented answer that the numeric check had missed, and three false ones, so
it is not in the checker (see the PR).

No model is called. Course pack text is public course material and stays on this machine.

    python eval/grounding-check/run.py --answers <m1_m2 results/before.json> <results/after.json>
"""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PACKS = HERE.parent / "course-rag-packs"
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(PACKS))

import run as rag  # noqa: E402  (the course pack harness)

from app.core.schemas import AskRequest, RequestContext  # noqa: E402
from app.rag.evidence import check_numeric_claim, evidence_from_chunks  # noqa: E402
from app.verify.checkers import grounding  # noqa: E402

RESULTS = HERE / "results"


def passages_for(rows: list[dict], k: int) -> dict[tuple[str, str], list]:
    """The retrieved chunks of every answered question, by (pack, question id)."""
    out = {}
    for pack in sorted({r["pack"] for r in rows}):
        pack_dir = rag.PACKS_DIR / pack
        manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
        questions = {q["id"]: q for q in rag.load_questions(pack)}
        with tempfile.TemporaryDirectory(prefix="g198-") as tmp:
            retriever, _, _ = rag.build_index(pack_dir, manifest, Path(tmp))
            for r in rows:
                if r["pack"] != pack or (pack, r["id"]) in out:
                    continue
                q = questions[r["id"]]
                kind = "logistics" if q["type"] == "logistics" else "concept"
                out[(pack, r["id"])] = (q["question"], retriever.retrieve(rag.COURSE_ID, q["module_order"],
                                                                          q["question"], k=k,
                                                                          question_kind=kind))
    return out


def missing_numbers(answer: str, chunks: list, strip: bool) -> int:
    """Sentences with a numeric claim absent from every single passage, as in GroundingChecker.check;
    `strip=False` is the check before G1-98, which also counted citation markers and list numbers."""
    records = evidence_from_chunks(chunks)
    text = grounding.claim_text(answer) if strip else answer
    return sum(check_numeric_claim(s, records).status == "numeric_evidence_missing"
               for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip())


def components(answer: str, question: str, chunks: list) -> dict:
    """What the checker looks at, and its verdict."""
    request = AskRequest(student_id="eval", topic="eval", question=question)
    ctx = RequestContext(request_id="eval", request=request, answer=answer, passages=chunks)
    texts = [c.text for c in chunks]
    share, n = grounding.supported_share(answer, texts)
    return {"share": round(share, 3), "sentences": n,
            "numbers_before": missing_numbers(answer, chunks, strip=False),
            "numbers_after": missing_numbers(answer, chunks, strip=True),
            "warn": grounding.GroundingChecker(None).check(ctx).status == "warn"}


LOW = grounding.SUPPORTED_SHARE
RULES = {
    "checker before G1-98 (low overlap or numbers)": lambda c: c["share"] < LOW or c["numbers_before"] > 0,
    "low overlap only": lambda c: c["share"] < LOW,
    "numbers, before G1-98 (citations and list numbers count)": lambda c: c["numbers_before"] > 0,
    "numbers, after G1-98": lambda c: c["numbers_after"] > 0,
    "checker after G1-98": lambda c: c["warn"],
}


def rates(rows: list[dict], warned: list[bool]) -> dict:
    pos = [w for r, w in zip(rows, warned, strict=True) if r.get("invented")]
    neg = [w for r, w in zip(rows, warned, strict=True) if not r.get("invented")]
    return {"warned_on_invented": f"{sum(pos)}/{len(pos)}",
            "recall": round(sum(pos) / len(pos), 3) if pos else None,
            "warned_on_not_invented": f"{sum(neg)}/{len(neg)}",
            "false_warning_rate": round(sum(neg) / len(neg), 3) if neg else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--answers", type=Path, nargs="+", required=True)
    ap.add_argument("--k", type=int, default=4)
    a = ap.parse_args()
    rows = []
    for path in a.answers:
        answers = json.loads(path.read_text(encoding="utf-8"))
        rows += [dict(r, run=path.stem) for r in answers if "invented" in r]
    retrieved = passages_for(rows, a.k)
    per_row = [{"run": r["run"], "pack": r["pack"], "id": r["id"], "invented": bool(r.get("invented")),
                **components(r["answer"], *retrieved[(r["pack"], r["id"])])} for r in rows]
    metrics = {"answers": len(rows)}
    for label, rule in RULES.items():
        metrics[label] = rates(rows, [rule(c) for c in per_row])
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    (RESULTS / "rows.json").write_text(json.dumps(per_row, indent=1), encoding="utf-8")
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    # answers are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
