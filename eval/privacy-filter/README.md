# E6: privacy filter evaluation

Does the privacy filter find the personal information in student questions, without hiding course terms, and
which upgrade is worth it? All data is fictional.

| File | What |
|---|---|
| `make_question_bank.py` → `question_bank.json` | 62 PII-free carrier questions written by qwen, reviewed by hand |
| `make_cases.py` → `cases.jsonl` | main set, 404 cases: 208 positive, 112 negative, 30 hard, 15 French, 21 multi-turn, 18 out-of-scope; templates + question bank |
| `make_holdout.py` → `holdout_raw.jsonl`, `holdout2_raw.jsonl` | held-out texts written by gemma4 (different model, no templates) |
| `holdout.jsonl`, `holdout2.jsonl` | the same texts labelled by hand; v1 = dev, v2 = test (written after the rules were frozen); see `holdout_review.md` |
| `run.py` | all configurations, metrics with Wilson intervals, ablation, misses → `results/<set>/report.md`, `metrics.json`, `predictions.jsonl`, SVG charts |
| `exposure.py` | what would actually reach the cloud per configuration and set → `results/exposure.md` |
| `generalize_eval.py` | the hypothetical rewrite (`privacy.health_detail_policy: generalize`) with the real local model, on every personal-health question of the main set and held-out v2: how many pass, identifiers left → `results/generalize.md` |
| `utility.py` | answer quality after redaction (placeholders, surrogates, hypothetical rewrite), judged by a second model → `results/utility.md` |
| `spot_check.md` | 50 random labels of the main set checked |
| `ece_cases.jsonl`, `ece.py` | engineering courses (task Z11): 47 fictional ECE questions (22 positive: fake keys and tokens, also inside JSON and Python dictionaries, lab addresses, repository URLs, names and numbers; 25 negative: course terms) → `results/ece/report.md`, `general` vs `ece` profile |
| `make_course_sets.py` → `ece_holdout.jsonl`, `cs_holdout.jsonl`, `life_holdout.jsonl`, `general_holdout.jsonl`, `course_sets.py` | held-out sets per course type (task Z22), 25 to 41 fictional questions each, written blind; `course_sets.py` runs each with its course profile and with `general` → `results/z22/metrics.json`; after the Z22b rule changes: `results/z22b/` (report with E6 before and after) |
| `make_bme_set.py` → `bme_holdout_raw.jsonl`, `bme_holdout.jsonl`, `bme_holdout_disagreements.jsonl`, `bme_holdout_labels.jsonl` | the biomedical engineering set (X10): fictional messages written by two model families through OpenRouter (Claude Haiku 5.5, GPT-6 Luna), labelled by two stronger models (Claude Sonnet 5.5, GPT-6.1 Terra); rows both agree on go to `bme_holdout.jsonl`, the others are decided by hand; scored by `course_sets.py` with `general`, `medical_science`, `ece` and `biomedical_engineering` |
| `make_holdout6.py` → `holdout6_raw.jsonl`, `holdout6.jsonl`, `holdout6_disagreements.jsonl`, `holdout6_labels.jsonl` | a fresh held-out medical set (Z22, 2026-11-29): 102 fictional messages written by Claude Haiku 5.5 and GPT-6 Luna through OpenRouter after the Z22b/c/d and Z25b/c rules were frozen, labelled by Claude Sonnet 5.5 and GPT-6.1 Terra; 67 agreed, 35 decided by Z (shorter core span; S6019, S6057; S6008 health span is the medication alone, review). `run.py --fast`: a5_rules entity leak 49.4%, health kept local 77.3% / other cloud-eligible 86.2%; `run.py --beta --llm-check-only` (the app, `b2_llm_classify`): 97.7% / 77.6%, in line with v1 to v5 (`results/holdout6`, `results/holdout6_beta`) |
| `results/x10b/` | X10b rule changes for biomedical engineering text: E6 and the course sets before and after (`report.md`) |
| `results/z22d/report.md` | Z22d: health conditions the term list did not know and the local model's check on by default; E6 before and after, how many questions the check reads |

```
.venv\Scripts\python eval\privacy-filter\run.py                       # main set, all configurations (~10 min with the local model, VLLM_BASE_URL)
.venv\Scripts\python eval\privacy-filter\run.py --fast                # rules only, ~1 min
.venv\Scripts\python eval\privacy-filter\run.py --beta --cases eval\privacy-filter\holdout4.jsonl --out eval\privacy-filter\results\beta_holdout4   # Beta configurations (results/beta.md)
.venv\Scripts\python eval\privacy-filter\run.py --cases eval\privacy-filter\holdout2.jsonl --out eval\privacy-filter\results\holdout_test
.venv\Scripts\python eval\privacy-filter\exposure.py
.venv\Scripts\python eval\privacy-filter\utility.py                   # ~30 min, local model + judge
.venv\Scripts\python eval\privacy-audit\run.py --e6                   # end to end through the API (E4 harness)
```

Configurations: `presidio_default` (benchmark), `ours_sm`, `ours_lg`, `app_mvp` (MVP recognizers + identity
terms), `a5_rules` (all recognizers, now the app configuration), `a2_trf` (spaCy transformer), `a3_gliner_only`,
`a3_rules_gliner`, `a4_rules_llm` (rules + local qwen second pass on the sanitized text). The extra libraries for
A2/A3 (torch, gliner, spacy-transformers, protobuf, `en_core_web_trf`) are evaluation-only and not project
dependencies.

**Read the main-set numbers as optimistic**: the rules were developed on that set. The held-out test set
(`results/holdout_test/`) is the honest estimate.
