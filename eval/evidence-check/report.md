# Y22: the evidence check on course material (2026-12-06)

`run.py` collects the pairs, `report.py` computes the numbers (`results/metrics.json`; open-pack pairs in
`results/pairs.jsonl`; BMG5109 aggregate numbers only).

## Set

- **Questions:** 197 content questions.
  - 181 are the concept and application questions of S11 on the eight open packs.
  - 16 are on BMG5109's lecture notes 1 to 4, written for Y22 (note 5 repeats note 3).
  - Course questions (logistics) are left out: since Y21 a capable course question goes local without this check.
- **Passages:** the 4 the product retrieves per question (the question's module, concept kind), 788 in all.
- **Scores:** the check's own, per 100-word window and per question unit. Like `assess_evidence`, a compound
  question ("What is pseudocode, and why write it before real code?") is split by `question_units()` (32 of the
  181 open-pack questions), and it counts as supported only when every unit is. The models are:
  - relevance with `cross-encoder/ms-marco-MiniLM-L6-v2`;
  - answerability with `cross-encoder/qnli-electra-base`;
  - plus the retriever's score, and `BAAI/bge-reranker-base` as an alternative relevance model.
- **Labels:** by the trusted local vLLM (Qwen3.5-9B, thinking off), reading the question and the whole passage.
  - `relevant`: the passage is about what is asked.
  - `answers`: yes, partly or no.
- **Label check:** the reviewer read 24 random pairs and agreed on relevance for 20 (83%). The 4 differences are
  all the model being generous: a slide that is only a title, an outline that lists the topic, an overview
  that is on the subject but not on the dosing asked. So precision below is measured against generous labels.

## What the check does on course text

At the shipped setting (relevance 0.6, then answerability 0.8):

| Course type | Passages | Relevance P / R | Questions the check finds supported: P / R (answerable / all) |
|---|---|---|---|
| biomedical_engineering (BMG5109) | 64 | 0.87 / 0.65 | 0.92 / 0.92 (12 / 16) |
| computer_science | 180 | 0.94 / 0.41 | 1.00 / 0.50 (28 / 45) |
| ece | 180 | 0.97 / 0.44 | 0.67 / 0.30 (27 / 45) |
| life_science | 184 | 1.00 / 0.40 | 0.77 / 0.45 (29 / 46) |
| medical_science | 180 | 0.91 / 0.30 | 0.74 / 0.50 (28 / 45) |
| **All** | 788 | **0.94 / 0.41** | **0.81 / 0.48** (124 / 197) |

The relevance model, trained on web search queries, gives a score near 0 to many passages that are plainly on
topic. Slides turned into text are short and full of symbols, and the model was not trained on them. Examples
from the reviewed sample:

- the RLC damping slide;
- the memory element slide;
- the binary search pseudocode;
- the inhaled-NO paragraph for pulmonary hypertension.

When it does pass a passage, it is almost always right (precision 0.87 to 1.00). The check therefore misses
much more than it wrongly accepts: 52% of the questions whose material answers them find no support, and
they go to the cloud.

The answerability model is erratic on slides: 1.00 for a lecture's table of contents, 0.19 for the slide
that states the noise margin asked for. It is the main source of the remaining false "supported".

## Settings tried

| Setting (all course types) | Relevance P / R | Questions P / R |
|---|---|---|
| 0.6 / 0.8 (shipped) | 0.944 / 0.411 | 0.811 / 0.484 |
| 0.3 / 0.8 | 0.947 / 0.518 | 0.775 / 0.556 |
| **0.1 / 0.8 (chosen)** | **0.948 / 0.618** | **0.755 / 0.597** |
| 0.05 / 0.8 | 0.936 / 0.663 | 0.745 / 0.637 |
| 0.1 / 0.5 | 0.948 / 0.618 | 0.752 / 0.613 |
| bge-reranker-base at 0.1 (relevance only, whole question) | 0.946 / 0.629 | - |
| the retriever's score at 0.3 | 0.94 / 0.23 | - |

- **Lower relevance threshold:** precision stays at 0.94 down to 0.1, and recall rises from 0.41 to 0.62.
  At the question level, 24 more questions find support and none loses it. The labels of those 24:
  - 14 have a passage that answers them;
  - 10 have one that answers part of them (they count as false "supported" in the table, which is why
    question precision falls from 0.81 to 0.76);
  - none has only unrelated passages, at 0.6 or at 0.1.

  So the lower bar lets through passages that are on topic and answer at least part of the question, not
  passages that make the answer claim support it does not have. The X2 notes stay true: the passages the answer may use are the relevance-passed
  ones, still at 0.94 precision.
- **Per course type:** with 45 questions per type, the best threshold differs by noise only. Each type gains
  question recall at 0.1, or keeps it:
  - computer science 0.50 → 0.57;
  - ECE 0.30 → 0.44;
  - life science 0.45 → 0.55;
  - medical science 0.50 → 0.68;
  - BMG5109 0.92, unchanged.

  Question precision moves by up to 11 points, a few questions each, all of them partly answered (computer
  science 1.00 → 0.89, BMG5109 0.92 → 0.85, life science 0.77 → 0.70; ECE 0.67 → 0.71). One threshold for
  all types; no per-type setting.
- **Another relevance model:** bge-reranker-base is about as good at the same precision (recall 0.63 against
  0.62 at 0.1) but adds a 1.1 GB model and its latency to every question. Not worth it now.
- **The retriever's score:** not a usable second signal (recall 0.23 at 0.3, near 0 above).
- **Answerability:** lowering it to 0.5 adds little and lets more of its erratic high scores count. It stays
  at 0.8.

## Chosen setting

`routing.relevance_threshold: 0.1` in `config.yaml` (and the code default), answerability unchanged. Only the
evidence check changes, so the routing reports (`eval/routing-ece`, `eval/routing-bme`, capability gate)
and E6 (privacy) are unaffected.
