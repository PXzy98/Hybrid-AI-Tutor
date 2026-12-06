# Y22: the evidence check on course material

Precision and recall of the relevance and answerability models of the evidence check
(`app/routing/evidence.py`) on course passages, per course type, against labels by the trusted local model.

```
python eval/evidence-check/run.py --packs <unpacked demo courses> [--bmg <BMG5109 folder>] \
    --env-file .env --alt-relevance BAAI/bge-reranker-base
python eval/evidence-check/report.py [--bmg <temp>/y22_bmg_pairs.jsonl]
```

BMG5109's material is not in the repository (authorized for any use by the project lead on 2026-12-05); its
pairs go to the system temp folder and only its aggregate numbers are in `results/metrics.json`.

Results and the chosen setting: [report.md](report.md).
