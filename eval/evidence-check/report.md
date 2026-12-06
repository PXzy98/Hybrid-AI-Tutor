# Y22: the evidence check on course material (2026-12-06)

`run.py` collects the pairs, `report.py` computes the numbers (`results/metrics.json`; open-pack pairs in
`results/pairs.jsonl`; BMG5109 aggregate numbers only).

## Set

- **Questions:** 197 content questions.
  - 181 are the concept and application questions of S11 on the eight open packs.
  - 16 are on BMG5109's lecture notes 1 to 4, written for Y22 (note 5 repeats note 3).
  - Course questions (logistics) are left out: since Y21 a capable course question goes local without this check.
- **Passages:** the 4 the product retrieves per question (the question's module, concept kind), 788 in all.
- **Scores:** the check's own, per 100-word window:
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

| Course type | Passages | Relevance P / R | Questions with a supported passage: P / R (answerable / all) |
|---|---|---|---|
| biomedical_engineering (BMG5109) | 64 | 0.87 / 0.67 | 0.80 / 1.00 (12 / 16) |
| computer_science | 180 | 0.94 / 0.41 | 0.88 / 0.54 (28 / 45) |
| ece | 180 | 0.97 / 0.43 | 0.69 / 0.33 (27 / 45) |
| life_science | 184 | 1.00 / 0.37 | 0.71 / 0.52 (29 / 46) |
| medical_science | 180 | 0.93 / 0.30 | 0.77 / 0.61 (28 / 45) |
| **All** | 788 | **0.95 / 0.40** | **0.77 / 0.55** (124 / 197) |

The relevance model, trained on web search queries, gives a score near 0 to many passages that are plainly on
topic. Slides turned into text are short and full of symbols, and the model was not trained on them. Examples
from the reviewed sample:

- the RLC damping slide;
- the memory element slide;
- the binary search pseudocode;
- the inhaled-NO paragraph for pulmonary hypertension.

When it does pass a passage, it is almost always right (precision 0.87 to 1.00). The check therefore misses
much more than it wrongly accepts: 45% of the questions whose material answers them find no support, and
they go to the cloud.

The answerability model is erratic on slides: 1.00 for a lecture's table of contents, 0.19 for the slide
that states the noise margin asked for. It is the main source of the remaining false "supported".

## Settings tried

| Setting (all course types) | Relevance P / R | Questions P / R |
|---|---|---|
| 0.6 / 0.8 (shipped) | 0.947 / 0.403 | 0.773 / 0.548 |
| 0.3 / 0.8 | 0.944 / 0.495 | 0.755 / 0.621 |
| **0.1 / 0.8 (chosen)** | **0.943 / 0.594** | **0.755 / 0.669** |
| 0.05 / 0.8 | 0.936 / 0.641 | 0.748 / 0.694 |
| 0.1 / 0.5 | 0.943 / 0.594 | 0.748 / 0.694 |
| bge-reranker-base at 0.1 (relevance only) | 0.946 / 0.629 | - |
| the retriever's score at 0.3 | 0.94 / 0.23 | - |

- **Lower relevance threshold:** precision stays at 0.94 down to 0.1, and recall rises from 0.40 to 0.59.
  At the question level, 22 more questions find support. The labels of those 22:
  - 15 have a passage that answers them;
  - 7 have one that answers part of them;
  - none has only unrelated passages.

  So the lower bar lets through passages that are on topic, not passages that make the answer claim
  support it does not have. The X2 notes stay true: the passages the answer may use are the relevance-passed
  ones, still at 0.94 precision.
- **Per course type:** with 45 questions per type, the best threshold differs by noise only. Each type gains
  recall at 0.1:
  - computer science 0.54 → 0.64;
  - ECE 0.33 → 0.48;
  - life science 0.52 → 0.62;
  - medical science 0.61 → 0.79;
  - BMG5109 already 1.00.

  Question precision moves by at most 5 points (BMG5109 0.80 → 0.75, one question of 16; medical 0.77 → 0.73;
  computer science 0.88 → 0.90). One
  threshold for all types; no per-type setting.
- **Another relevance model:** bge-reranker-base is slightly better at the same precision (recall 0.63 against
  0.59 at 0.1) but adds a 1.1 GB model and its latency to every question. Not worth it now.
- **The retriever's score:** not a usable second signal (recall 0.23 at 0.3, near 0 above).
- **Answerability:** lowering it to 0.5 adds little and lets more of its erratic high scores count. It stays
  at 0.8.

## Chosen setting

`routing.relevance_threshold: 0.1` in `config.yaml` (and the code default), answerability unchanged. Only the
evidence check changes, so the routing reports (`eval/routing-ece`, `eval/routing-bme`, capability gate)
and E6 (privacy) are unaffected.
