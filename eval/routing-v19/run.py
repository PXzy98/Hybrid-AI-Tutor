"""V19: the shared routing heads before and after #189, per course type (no hosted model, no answers).

#189 replaced the shared heads of `data/routing/models` (trained on the 500 medical seed rows) by heads
trained on the seed rows plus the 143 scored ECE/CS rows of `data/routing/ece_cs_questions.jsonl`. Both are
compared with the capability gate of `SemanticRouter` (`eval/routing-ece/run.py`, `decide`):

1. **Questions neither was trained on**: the S11 questions of the eight open packs (concept, application,
   logistics; intended route local under the labelling rule of the seed, since the material covers them;
   near copies of an ECE/CS training row left out) and the X10 biomedical engineering set
   (`data/routing/bme_questions.jsonl`, both labels). Each S11 pack is scored under its course type.
2. **The medical seed, cross-validated**: both recipes are refitted on 4 of 5 folds of the seed (grouped by
   paraphrase group) and scored on the fifth; the second recipe also gets all ECE/CS rows. The shipped
   heads saw every seed row, so their seed accuracy says nothing.
3. **Consistency**: the share of paraphrase groups (seed, BME) whose rows all get the same route, and the
   share of questions on which the LR and SVM heads agree.

The heads before #189 are read from git (`b9c1af9^`). Usage (repository root):
python eval/routing-v19/run.py [--out DIR]
"""
import argparse
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "routing-ece"))

from run import fit_arrays, predict  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.routing.models import encode, load_weights  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = ROOT / "data" / "routing"
PACKS = ROOT / "eval" / "course-rag-packs" / "questions"
BEFORE = "b9c1af9^"  # the commit before #189
NEAR_COPY = 0.9  # cosine similarity of the normalised sentence embeddings
METHODS = ("lr", "svm")
# the course types of the packs (data/demo_courses/README.md), so the packs need not be unpacked
COURSE_TYPE = {"mit_hst151_pharmacology": "medical_science", "mit_hst035_pathology": "medical_science",
               "mit_7_03_genetics": "life_science", "mit_7_016_intro_biology": "life_science",
               "mit_6_002_circuits": "ece", "mit_res_6_007_signals": "ece",
               "mit_6_006_algorithms": "computer_science", "harvard_cs50x": "computer_science"}


def rows_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def heads_before(folder: Path) -> None:
    for method in METHODS:
        blob = subprocess.run(["git", "show", f"{BEFORE}:data/routing/models/semantic_{method}.npz"],
                              cwd=ROOT, capture_output=True, check=True).stdout
        (folder / f"semantic_{method}.npz").write_bytes(blob)


def local_share(preds: list[dict]) -> float:
    return round(sum(p["route"] == "local" for p in preds) / len(preds), 3) if preds else None


def accuracy(rows: list[dict], preds: list[dict]) -> dict:
    truth = ["cloud" if r["cloud_required"] else "local" for r in rows]
    n = len(rows)
    out = {"n": n, "accuracy": round(sum(p["route"] == t for p, t in zip(preds, truth, strict=True)) / n, 3)}
    for label in ("local", "cloud"):
        idx = [i for i, t in enumerate(truth) if t == label]
        hits = sum(preds[i]["route"] == label for i in idx)
        out[f"{label}_recall"] = round(hits / len(idx), 3) if idx else None
    return out


def group_consistency(rows: list[dict], preds: list[dict]) -> dict:
    routes = defaultdict(set)
    for r, p in zip(rows, preds, strict=True):
        routes[r["group"]].add(p["route"])
    multi = [v for g, v in routes.items() if sum(r["group"] == g for r in rows) > 1]
    return {"groups": len(multi), "consistent": round(sum(len(v) == 1 for v in multi) / len(multi), 3)
            if multi else None}


def cross_validated(seed, seed_x, ece, ece_x, cfg) -> dict:
    from sklearn.model_selection import StratifiedGroupKFold

    y = np.array([r["cloud_required"] for r in seed])
    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42).split(seed_x, y,
                                                                                  [r["group"] for r in seed])
    out = {m: {"before": [], "after": []} for m in METHODS}
    for train, test in folds:
        test_rows = [seed[i] for i in test]
        for method in METHODS:
            for name, (x, rows) in {
                "before": (seed_x[train], [seed[i] for i in train]),
                "after": (np.vstack([seed_x[train], ece_x]), [seed[i] for i in train] + ece),
            }.items():
                meta, arr = fit_arrays(x, rows, method, cfg)
                out[method][name].append(accuracy(test_rows, predict(seed_x[test], meta, arr, cfg)))
    summary = {}
    for method, by in out.items():
        summary[method] = {}
        for name, runs in by.items():
            n = sum(r["n"] for r in runs)
            summary[method][name] = {
                "n": n, "accuracy": round(sum(r["accuracy"] * r["n"] for r in runs) / n, 3),
                "folds": [r["accuracy"] for r in runs]}
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    cfg = get_settings().routing
    tmp = Path(tempfile.mkdtemp(prefix="v19-heads-"))
    heads_before(tmp)
    configs = {"before": cfg.model_copy(update={"model_dir": str(tmp)}), "after": cfg}

    s11 = [dict(r, pack=p.stem) for p in sorted(PACKS.glob("*.jsonl")) for r in rows_of(p)]
    bme, seed = rows_of(DATA / "bme_questions.jsonl"), rows_of(DATA / "seed.jsonl")
    ece = [r for r in rows_of(DATA / "ece_cs_questions.jsonl") if not r["uncertain"]]
    x = {name: encode([r["question"] for r in rows], cfg)
         for name, rows in (("s11", s11), ("bme", bme), ("seed", seed), ("ece", ece))}
    # S11 and the ECE/CS rows were written from the same packs: leave out the S11 questions that are near
    # copies of a row the new heads were trained on
    near = (x["s11"] @ x["ece"].T).max(axis=1) >= NEAR_COPY
    s11_all = len(s11)
    s11, x["s11"] = [r for r, n in zip(s11, near, strict=True) if not n], x["s11"][~near]

    res = {"before": BEFORE, "s11_questions": s11_all, "s11_near_copies_left_out": int(near.sum()),
           "s11": {}, "bme": {}, "consistency": {}}
    for name, c in configs.items():
        for method in METHODS:
            meta, arr = load_weights(c, method)  # the shared heads (a course type without its own)
            p_s11 = predict(x["s11"], meta, arr, c)
            p_bme = predict(x["bme"], meta, arr, c)
            p_seed = predict(x["seed"], meta, arr, c)
            by_type = defaultdict(list)
            for r, p in zip(s11, p_s11, strict=True):
                by_type[COURSE_TYPE[r["pack"]]].append(p)
                by_type[f"{COURSE_TYPE[r['pack']]}/{r['type']}"].append(p)
            by_type["all"] = p_s11
            res["s11"].setdefault(method, {})[name] = {
                k: {"n": len(v), "local_share": local_share(v),
                    "outside_support": round(sum(not q["reason"].startswith("local") and "unreliable" in
                                                 q["reason"] for q in v) / len(v), 3)}
                for k, v in sorted(by_type.items())}
            res["bme"].setdefault(method, {})[name] = {
                **accuracy(bme, p_bme),
                "outside_support": round(sum("unreliable" in q["reason"] for q in p_bme) / len(bme), 3)}
            res["consistency"].setdefault(method, {})[name] = {
                "seed_groups": group_consistency(seed, p_seed), "bme_groups": group_consistency(bme, p_bme)}
            res.setdefault("_preds", {}).setdefault(name, {})[method] = (p_s11, p_bme)
    for name in configs:
        agree = {}
        for key, idx in (("s11", 0), ("bme", 1)):
            a, b = (res["_preds"][name][m][idx] for m in METHODS)
            agree[key] = round(sum(p["route"] == q["route"] for p, q in zip(a, b, strict=True)) / len(a), 3)
        res["consistency"].setdefault("lr_svm_agreement", {})[name] = agree
    del res["_preds"]
    res["seed_cross_validated"] = cross_validated(seed, x["seed"], ece, x["ece"], cfg)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "metrics.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1)[:6000])
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
