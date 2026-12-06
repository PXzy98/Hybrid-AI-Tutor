# V19: the shared routing heads before and after #189 (2026-12-06)

`run.py` computes the numbers; `results/metrics.json` holds them all.

#189 replaced the shared heads (trained on the 500 medical seed rows) with heads trained on the seed rows plus
the 143 scored ECE/CS rows of T4. Each comparison below uses the capability gate of `SemanticRouter`. The
evidence check and the Y21 course-question rule come after the gate and are not part of these numbers.

## Questions neither set of heads was trained on

The S11 questions of the eight open packs. Their intended route is local: concept, application and logistics
questions that the course material covers. 21 of the 237 are left out because they are near copies (cosine ≥ 0.9)
of an ECE/CS training row. Share routed local, LR heads (SVM within 4 points, in `metrics.json`):

| Course type | n | Before | After | Outside the training support: before → after |
|---|---|---|---|---|
| computer_science | 47 | 0.43 | **0.98** | 0.57 → 0.02 |
| ece | 51 | 0.61 | **0.94** | 0.39 → 0.00 |
| life_science | 59 | 0.95 | 0.97 | 0.03 → 0.02 |
| medical_science | 59 | 0.98 | 0.98 | 0.00 → 0.00 |
| all | 216 | 0.76 | 0.97 | 0.23 → 0.01 |

Before #189, most of the ECE and CS questions went to the cloud because of the out-of-distribution gate:
they were too far from every medical training question. The medical and life science questions route the
same as before.

The X10 biomedical engineering set (154 questions, both labels) is new to both sets of heads. Under the
shared heads, the LR accuracy goes from 0.77 to 0.90. Local recall goes from 0.89 to 0.99 and cloud recall
from 0.31 to 0.53. Biomedical engineering courses use their own heads (X10), so this only shows that the new
shared heads generalise better to a subject they have not seen.

## The medical seed, cross-validated

The shipped heads saw every seed row, so their accuracy on the seed tells nothing. For this test both recipes
are refitted on 4 of 5 folds of the seed (grouped by paraphrase group) and scored on the fifth fold. The
second recipe also gets all the ECE/CS rows.

| Heads | Before (seed only) | After (seed + ECE/CS) |
|---|---|---|
| LR | 0.946 | 0.944 |
| SVM | 0.966 | 0.960 |

The difference is 1 question in 500 for LR and 3 for SVM, within the spread between folds (0.92 to 0.98).
**The medical routing is not worse.**

## Consistency

- **Paraphrase groups routed the same:**
  - seed: LR 0.98 → 0.96, SVM 1.00 → 0.99 (85 groups; at most 1 group changes);
  - BME: LR 0.82 → 0.85, SVM 0.80 → 0.87 (55 groups).
- **LR and SVM agree:** 0.99 → 0.98 on S11, 0.99 → 0.99 on BME.

## G1-99 (the 82.9% routing agreement)

The 82.9% figure ("final routing agreement", Sprint 3 TODO list) is not reproduced by any evaluation in the
repository or its history. None of the measures above gives 82.9% with the heads before #189. The closest is
the paraphrase-group consistency on the BME set (0.82, LR), and that set did not exist in Sprint 3. Without the
original measurement its root cause cannot be confirmed. The largest source of routing disagreement that the
data do show was the out-of-distribution gate on courses that are not medical, and #189 removed it (table
above). The person who measured 82.9% should say what was compared, so it can be rerun with `run.py`.

## G1-178 (T15)

- **Done by #189:** the training data now include questions of other subjects, and the ECE/CS and medical
  evaluations are not worse (above; `eval/routing-ece` for T4).
- **Thresholds per course type:** not needed. With the new heads every course type except biomedical
  engineering (own heads, X10) routes as intended, and Y22 found no gain from per-type evidence thresholds.
- **"Harder ECE questions are answered with course sources":** depends on the evidence check (Y22 lowered its
  relevance threshold) and is not measured here.
