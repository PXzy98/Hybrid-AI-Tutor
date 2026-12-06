# Y23: a question routes the same alone and inside a conversation (2026-12-06)

`python eval/follow-up/run.py` (method in its docstring; numbers in `results/metrics.json`, the questions
whose gate changed in `results/changed.jsonl`). Every question of the three labelled routing sets is routed
by the capability gate of its course type's shipped heads, alone and after three other questions of the same
set (a fixed random sample).

| Set (course type) | Questions | Gate changed by the earlier questions: before Y23 | after Y23 | Gate agrees with the label: alone | before | after |
|---|---|---|---|---|---|---|
| seed (medical) | 500 | 133 | **0** | 494 | 365 | **494** |
| ece_cs (ECE, CS) | 160 | 49 | **0** | 156 | 113 | **156** |
| bme (biomedical) | 154 | 24 | **0** | 138 | 118 | **138** |
| All | 814 | 206 (25%) | **0** | 788 (96.8%) | 596 (73.2%) | **788 (96.8%)** |

- Before Y23 the router embedded the last four student questions with the current one, so one question in
  four changed its gate decision only because of what was asked before it (the 2026-12-01 case: a
  self-contained question went local alone and to the cloud as the fourth question).
- After Y23 a self-contained question is routed on its own words. None of the 814 questions is read as a
  follow-up, so the routing reports of each course type (single questions) are unchanged, and the
  conversation case equals them.
- The follow-up test does read real follow-ups: the 12 follow-ups of the Y20 set (`eval/own-learning/`) are
  all read as follow-ups, and the 6 about the conversation itself go local (54 of 54 expected-local questions
  of that set route local).
- An ordering note: the routing sets are sorted by label (a question's neighbour shares its label 95-98% of
  the time), so a conversation of the questions just before it would carry its label into the context and
  make the "before" look better than it is. Hence the random sample.
