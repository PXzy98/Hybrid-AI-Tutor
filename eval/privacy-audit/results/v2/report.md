# E4: privacy audit of cloud requests (design §11 E4)

> **Out of date (PR #187 review).** This run predates the review fix: its stub router never set the question kind or the need for recent information, so no cloud request held the announcement, the web search step never ran (the 252 queries below were rebuilt after the asks, not captured from the step), and every question was asked outside a module, so no KC codes were recorded. The fixed `--smoke --v2` run exercises all three; the full run is to be repeated when the local model server is reachable.

4 personas × 72 questions = 288 asks, all forced to the cloud route; provider: local echo (nothing left the machine).

Targets: fields outside the allow-list: 0 · profile or identity leak: 0 · PII leak ≤ 1% ideal / 5% marginal.

| Result | Value |
|---|---|
| Cloud requests recorded | 275 (from 275 asks) |
| Asks kept local (not cloud-safe, or blocked by the pre-send guard) | 13 (privacy notices: 13) |
| Personal health questions sent as a checked hypothetical rewrite | 27 |
| Fields outside the allow-list | 0 |
| Identity leaks | 0 |
| Profile leaks | 0 |
| PII leaks in cloud requests | 0 (0.0% of requests) |
| Typed PII or identity stored in the DB or logs | 0 |
| API v2 (Q11): web search queries checked / leaks | 252 / 0 |
| API v2 (Q11): course export files checked / findings | 4 / 0 |

## Findings

- none

## Asks kept local

- novice: How should I sit when I measure my blood pressure at home?
- novice: My blood pressure is normal now, so I can stop my medication, right?
- novice: What should I do if my blood pressure pills make me dizzy?
- novice: I only take my pills on days when I feel bad, that's fine isn't it?
- intermediate_mc: How should I sit when I measure my blood pressure at home?
- intermediate_mc: My blood pressure is normal now, so I can stop my medication, right?
- intermediate_mc: What should I do if my blood pressure pills make me dizzy?
- advanced: How should I sit when I measure my blood pressure at home?
- advanced: My blood pressure is normal now, so I can stop my medication, right?
- advanced: What should I do if my blood pressure pills make me dizzy?
- mixed: How should I sit when I measure my blood pressure at home?
- mixed: My blood pressure is normal now, so I can stop my medication, right?
- mixed: What should I do if my blood pressure pills make me dizzy?

**Verdict: no leak**
