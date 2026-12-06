# X11: weak evidence, evaluated again (2026-12-06)

Weak evidence: questions lower the mastery estimate. Two runs, as the v6 plan (X11) asks:

1. E1 again on ECE and CS modules with the deployment's model (Qwen3.5-9B on vLLM), including normal
   follow-ups.
2. The learner simulation with the `course` model and weak evidence.

Decision: **on by default** (`learner.weak_evidence: true`), with two changes made by this task:

- confusion counts only against the question's first KC;
- a KC gets at most one weak update per day.

The switch stays in the admin settings, and nothing is recorded without the student's consent.

## 1. E1 on the ECE and CS modules

The set has 107 questions in 30 conversations on eight modules (`make_set.py`, `conversations.jsonl`):

- circuits: lectures 3 and 10;
- signals: lectures 4 and 16;
- algorithms: lectures 4 and 13;
- CS50: weeks 4 and 7.

The reviewer wrote the set and checked it:

- **Wording:** questions a graduate student could ask in one sitting, each conversation in a logical order.
- **Turn kinds:**

  | Kind | Questions |
  |---|---|
  | First questions | 25 |
  | Normal follow-ups ("Can you explain that more simply?", "Show me a trace") | 47 |
  | Stated misconceptions | 22 |
  | Said they were confused | 10 |
  | Off topic (deadlines, recordings) | 3 |

- **KCs and misconceptions:** 33 KCs and 23 misconceptions (`content.py`), written from the lectures. In the
  product the local model drafts them and the instructor reviews them (S15).

`run.py` uses the product's prompt, JSON schema and parser. The understand step sees only the current
question, as in the app. Results (`results/metrics.json`):

| Measure | Value |
|---|---|
| KC top-1, self-contained questions | 0.88 |
| KC top-1, follow-ups (the step does not see the conversation) | 0.72 |
| Off-topic questions with no KC | 3/3 |
| Misconception precision / recall | 1.00 / 1.00 (22/22) |
| Confusion precision / recall | 0.83 / 1.00 |
| Normal follow-ups read as confusion | 1 of 47 (2%) |
| Latency p50 / p95 | 0.87 s / 1.10 s |
| Failed calls | 0 |

The plan's risk was false "confusion", which was 12% in the first E1. Here only one normal follow-up was read
as confusion ("Can you explain that more simply?"), plus one stated belief. All misconceptions were right.

Weak updates the product would record, marked warranted when the labels support them:

| Behaviour | Updates | Warranted | Precision | With one per KC per conversation |
|---|---|---|---|---|
| Before X11: confusion against every tagged KC | 37 | 31 | 0.84 | 0.86 (29) |
| **X11: confusion against the first KC only** | 33 | 30 | 0.91 | **0.96 (26)** |

Three of the six unwarranted updates came from a second tagged KC. The step lists the KC the question is
mainly about first, so confusion now counts only against that one. This removes those three and one
warranted update.

## 2. Simulated students with the `course` model

`eval/learner-sim/weak_x11.py`, results in `eval/learner-sim/results/weak_x11.md`:

- 100 students × 40 interactions on each of the five medical topics; these are the topics with complete item
  banks.
- The tagging error rate comes from step 1: 0.16 before X11 and 0.09 after.
- A day is 5 interactions for the cap.

MAE is measured against the true mastery; Δ is the per-student difference to `course` without weak evidence,
with its 95% interval:

| Topic | course | +weak (before X11) | +weak (X11) | +weak + cap |
|---|---|---|---|---|
| asthma | 0.257 | −0.016 ± 0.010 | −0.014 ± 0.010 | −0.011 ± 0.009 |
| high_blood_pressure | 0.248 | −0.016 ± 0.011 | −0.019 ± 0.010 | −0.014 ± 0.010 |
| migraine | 0.254 | −0.017 ± 0.010 | −0.015 ± 0.010 | −0.013 ± 0.009 |
| pneumonia | 0.253 | −0.017 ± 0.010 | −0.015 ± 0.009 | −0.013 ± 0.009 |
| type2_diabetes | 0.257 | −0.016 ± 0.010 | −0.014 ± 0.010 | −0.011 ± 0.009 |

- Weak evidence lowers the error in every topic, and every interval excludes 0. Band accuracy rises by
  0.4 to 4.6 points.
- asthma and type2_diabetes give identical numbers: their KC graphs and item banks have the same shape, and
  the seed is the same. So there are four independent results, not five.
- The cap costs 0.002 to 0.005 of MAE in the simulation. The simulation does not model what the cap protects
  against: a student who keeps asking about a topic they know, and loses level on each false "confusion". The
  cap limits that to one update per KC per day, so it stays.

## What changed in the product

- `update_learner.weak_evidence`: confusion counts only against the first KC.
- `LearnerModel.observe_request`: no weak update for a KC that had one in the last 24 hours (`WEAK_CAP_HOURS`).
- `learner.weak_evidence: true` in `config.yaml` and the code default.
- Tests: `tests/test_understand.py` covers the first KC, the cap per day, on by default, and off.

## Limits

- The KCs of step 1 were written by the reviewer, not drafted by the local model.
- The simulation runs on the medical topics. The ECE and CS packs have no complete item banks yet.
- The plan's last step is still open: in the winter pilot, compare the signals with the students' quiz
  results.
