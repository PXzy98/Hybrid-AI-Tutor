# E1: understand-step tagging (design §11)

Model `Qwen3.5-9B` on the local vLLM · 40 cases × 2 · thinking off, temperature 0, JSON schema with the topic's IDs. Cases are a DRAFT set (to be extended to 120–150 by the team).

| Metric | Value | Target (ideal / marginal) | Verdict |
|---|---|---|---|
| KC top-1 accuracy (74 questions with a KC) | 95% (70/74) | ≥ 85% / 75% | ✅ ideal |
| No-KC accuracy (6 off-topic) | 6/6 | — | informative |
| Misconception precision | 100% (14/14) | ≥ 80% / 70% | ✅ ideal |
| Misconception recall | 100% (14/14) | — | informative |
| Confusion accuracy | 98% | — | informative |
| Question-type accuracy | 75% | — | informative |
| Latency p50 / p95 | 0.87 s / 1.07 s | p50 ≤ 0.6 s | ❌ above target |
| Failed calls (step would be skipped) | 0 | 0 | ✅ |

## KC errors

- U10: gold ['HBP.2'] · predicted ['HBP.1', 'HBP.2'] · What is white coat hypertension?
- U15: gold ['HBP.3'] · predicted ['HBP.6'] · Can young people get high blood pressure too?
- U10: gold ['HBP.2'] · predicted ['HBP.1', 'HBP.2'] · What is white coat hypertension?
- U15: gold ['HBP.3'] · predicted ['HBP.6'] · Can young people get high blood pressure too?

## Misconception differences

- none

Decision rule (design §11 E1): below marginal → keep `learner.weak_evidence: false` and topic-only retrieval.
