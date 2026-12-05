# X10b: privacy rules for biomedical engineering text

Rule changes (task X10b), from the misses of the BME held-out set (`bme_holdout.jsonl`, results/x10):

| Rule | Where | Catches |
|---|---|---|
| `bme_health` (new, `biomedical_engineering` profile only) | `recognizers/biomedical.py` | a reading of the student or a relative with a value ("my resting HR on the wristband was 112", "my CGM dropped to 3.1 mmol/L", "my watch logged a resting heart rate of 104 bpm"); a device they have ("ive got a pacemaker"); a relative's test result ("my cousin's nerve test came back abnormal"); attributed abbreviations ("she has paroxysmal AFib") |
| lab signals are not health (`health_extra`, medical and BME profiles) | `POSSESSIVE_RE` | "my ECG trace / signal / plot …" is the lab setup, not the student's health |
| keys named in prose (`secret_token`, every course) | `NAMED_KEY_RE`, `LOGIN_PAIR_RE`, `sk_`/`pk_`/`rk_` keys | "the key FAKE-sk-notreal-4471", "my login key is FAKE-ECG-7Q", "admin login admin / Tr33-...", "sk_FAKE_7a3c91xq"; the value must mix letters and digits and contain "-" or "_" ("the key K2-7", "a 12-bit key" stay) |
| grades without a grade word next to the value (`grade_context`, every course) | `_WORK` (up to 3 words), `WORK_GOT_RE`, `OVERALL_RE`, "came back as" | "got a 71 on the ECG filter quiz", "came back as a B-", "report got 88/100", "an A- overall" |
| repositories on self-hosted code hosts (`repo_url`, ECE, CS, BME) | `OTHER_HOST_REPO_URL` | `https://git.example.org/<account>/<repo>`, any `https://…/<account>/<repo>.git` |

## E6 and the course sets, before (main fe79698) and after (this branch)

Rules only (`run.py --fast`, configuration `a5_rules`; `course_sets.py`; `ece.py`):

| Set | Leak before → after | Over-redaction before → after | Health sensitivity before → after |
|---|---|---|---|
| main set (cases) | 0.0 → 0.0 | 0.0 → 0.0 | 95.1 → 95.1 |
| holdout v1 | 9.0 → 9.0 | 0.0 → 0.0 | 95.2 → 95.2 |
| holdout v2 | 21.5 → 21.5 | 0.0 → 0.0 | 91.3 → 91.3 |
| holdout v3 | 27.4 → 26.9 | 0.0 → 0.0 | 76.3 → 77.2 |
| holdout v4 | 45.1 → 41.8 | 0.0 → 0.0 | 82.4 → 85.5 |
| holdout v5 | 36.2 → 33.7 | 12.8 → 12.8 | 92.9 → 92.9 |
| holdout6 (new medical set, not used to write the rules) | 48.1 → 44.4 | 9.5 → 9.5 | 77.3 → 79.5 |
| ECE cases (`ece.py`), ECE / CS / life science / general held-out sets | identical | identical | |
| **BME set, `biomedical_engineering`** | **58.7 → 26.7** | **25.0 → 10.0** (keep terms lost 8 → 4) | |
| BME set, `ece` / `medical_science` / `general` | 58.7 → 34.7 / 68.0 → 58.7 / 68.0 → 58.7 | unchanged / 25.0 → 10.0 / unchanged | |

No set is worse. Recall by type on the BME set with its profile: grade 29 → 100 %, repository URL 0 → 100 %,
secret 32 → 91 %, health detail 23 → 58 %; student number, e-mail and lab address stay at 100 %.

**Note.** The rules were written from the misses of the BME set, so that set is now a development set; holdout6,
written before and never looked at for these rules, is the independent check (leak 48.1 → 44.4 %, health
sensitivity 77.3 → 79.5 %).

Still missed on the BME set: 13 health details (wording without a value or a device: "my migraines have been
flaring up", "pins and needles in my left hand", "my hands get a bit shaky"), 7 names, 3 street addresses, 2 keys.

## Review changes

- The lab exemption of `health_extra` ("my ECG trace") now applies only to ECG/EKG and biosignal readings
  followed by a lab word; "my HIV data", "my blood pressure baseline is high" are found again.
- `bme_health` takes a generic test, study, report or result only after a medical word or a health term ("nerve
  test", "pneumonia test", "HbA1c test", "holter results"); "my unit test was failing", "my report was generated
  by Python", "got my exam results back" are no longer health details.

E6 rules only (`run.py --fast`, `a5_rules`), before (this branch merged with main 6cea451) and after the review
changes; holdout6 from the holdout6 branch:

| Set | Leak | Over-redaction | Health sensitivity | Health specificity |
|---|---|---|---|---|
| main set (cases) | 0.0 → 0.0 | 0.0 → 0.0 | 95.1 → 95.1 | 99.4 → 99.7 |
| holdout v1 to v5 | unchanged | unchanged | unchanged | unchanged |
| holdout6 | 45.7 → 45.7 | 9.5 → 9.5 | 79.5 → 79.5 | 86.2 → 86.2 |
| course sets (`course_sets.py`, BME set with all four profiles), ECE cases (`ece.py`) | identical | identical | | |

Two findings change: "My result was 52% on the practice test" is a grade and no longer a health detail (main
set), and "Just got my results back. My GPA is 3.9" no longer marks "results" (holdout v5; the migraine
medicine in the same message is still found). No set is worse.
