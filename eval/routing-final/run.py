"""G1-99: the final routing agreement (the gate, then the evidence check) on the open course packs.

Sprint 3 reported a capability classifier at 95.9% but a final routing agreement of only 82.9% (LR) / 80.0%
(SVM) once retrieval and the evidence check were added. That measurement is not in the repository
(eval/routing-v19/report.md). This script measures the same thing on today's data: the 181 concept and
application questions of the eight open packs, with the 4 passages the product retrieves and their evidence
scores (`eval/evidence-check/results/pairs.jsonl`, Y22).

- **Intended route:** local when some passage answers the question (label `yes` or `partly`, by the local
  model in Y22), else cloud.
- **Final route:** as `SemanticRouter.decide`: local when the capability gate of the shared heads says local
  AND either the heads do not require evidence (the evidence and freshness heads below
  `evidence_required_threshold` / `freshness_required_threshold`) or the evidence check finds every question
  unit supported (`assess_evidence`, as `eval/evidence-check/report.py` computes it); else cloud. Logistics
  questions are left out: since Y21 a course question goes local without this check.
- **States:** the heads before #189 (read from git) or after; the evidence thresholds before Y22 (relevance
  0.6, answerability 0.8), after Y22 (0.1, 0.8, shipped), and an option not shipped: relevance 0.1 without the
  answerability condition.

No model answers, no hosted API. Usage (repository root): python eval/routing-final/run.py
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def _load(name: str, path: Path):
    """Two evaluation scripts named run.py / report.py: load each by its path."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


supported = _load("y22_report", ROOT / "eval" / "evidence-check" / "report.py").supported  # assess_evidence
predict = _load("t4_routing", ROOT / "eval" / "routing-ece" / "run.py").predict  # the capability gate

from app.core.config import get_settings  # noqa: E402
from app.routing.models import encode, load_weights  # noqa: E402

HERE = Path(__file__).resolve().parent
PAIRS = ROOT / "eval" / "evidence-check" / "results" / "pairs.jsonl"
BEFORE_HEADS = "b9c1af9^"  # the commit before #189
THRESHOLDS = {"before Y22": (0.6, 0.8), "after Y22": (0.1, 0.8),
              "option: relevance 0.1, no answerability": (0.1, 0.0)}
METHODS = ("lr", "svm")


def requires_evidence(values: dict, cfg) -> bool:
    """SemanticAnalysis.requires_evidence of SemanticRouter.classify: the evidence head, or the freshness head
    (a question asking for current information always needs evidence)."""
    fresh = values["requires_fresh_evidence"] >= cfg.freshness_required_threshold
    return fresh or values["requires_evidence"] >= cfg.evidence_required_threshold


def heads_before(folder: Path) -> None:
    for method in METHODS:
        blob = subprocess.run(["git", "show", f"{BEFORE_HEADS}:data/routing/models/semantic_{method}.npz"],
                              cwd=ROOT, capture_output=True, check=True).stdout
        (folder / f"semantic_{method}.npz").write_bytes(blob)


def questions() -> list[dict]:
    by_id = defaultdict(list)
    for line in PAIRS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            by_id[(row["pack"], row["id"])].append(row)
    out = []
    for (pack, qid), passages in by_id.items():
        out.append({"pack": pack, "id": qid, "course_type": passages[0]["course_type"],
                    "question": passages[0]["question"], "passages": passages,
                    "intended": "local" if any(p["label_answers"] in ("yes", "partly") for p in passages)
                    else "cloud"})
    return out


def main() -> int:
    cfg = get_settings().routing
    tmp = Path(tempfile.mkdtemp(prefix="g199-heads-"))
    heads_before(tmp)
    heads = {"before #189": cfg.model_copy(update={"model_dir": str(tmp)}), "after #189": cfg}
    qs = questions()
    x = encode([q["question"] for q in qs], cfg)
    res = {"questions": len(qs), "intended_local": sum(q["intended"] == "local" for q in qs), "states": {}}
    for hname, hcfg in heads.items():
        for method in METHODS:
            meta, arr = load_weights(hcfg, method)
            preds = predict(x, meta, arr, hcfg)
            gate = [p["route"] for p in preds]
            needs = [requires_evidence(p, hcfg) for p in preds]
            for tname, (t_rel, t_ans) in THRESHOLDS.items():
                final = ["local" if g == "local" and (not need or supported(q["passages"], t_rel, t_ans))
                         else "cloud" for g, need, q in zip(gate, needs, qs, strict=True)]
                cause = defaultdict(int)  # why an intended-local question ended in the cloud
                for g, f, q in zip(gate, final, qs, strict=True):
                    if q["intended"] == "local" and f == "cloud":
                        cause["gate" if g == "cloud" else "evidence check"] += 1
                n = len(qs)
                intended = [q["intended"] for q in qs]
                res["states"][f"{hname}, {tname}, {method}"] = {
                    "gate_agreement": round(sum(map(str.__eq__, gate, intended)) / n, 3),
                    "gate_local_requiring_evidence": sum(g == "local" and need for g, need in zip(gate, needs,
                                                                                                 strict=True)),
                    "final_agreement": round(sum(map(str.__eq__, final, intended)) / n, 3),
                    "final_local_share": round(final.count("local") / n, 3),
                    "intended_local_sent_to_cloud": dict(cause),
                    "intended_cloud_kept_local": sum(f == "local" and q["intended"] == "cloud"
                                                     for f, q in zip(final, qs, strict=True)),
                }
    out = HERE / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    # a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
