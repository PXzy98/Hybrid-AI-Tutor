# Y16: gpt-6.2-sol against the current cloud model (2026-12-06)

v7 plan 1d, Y16: measure one newer OpenAI model against the current cloud connection before anyone switches.
**Nothing was switched**: the deployment's cloud model stays `deepseek-flash` until Z decides.

## What was compared

| | Current | Candidate |
|---|---|---|
| Model | `deepseek-flash` (DeepSeek API) | `gpt-6.2-sol` (OpenAI) |
| Client (the app's own) | `openai_compat`, Chat Completions, reasoning `default` | `openai_responses` (Y13), `store: false`, reasoning `medium` |
| Limit | `llm.cloud.max_tokens` 8192 | the same |

Both were called through `factory.build_llm_clients`, so each got the request the app would send.

- **Long cloud questions**: the 12 questions of V13 (`output_lengths.py cloud --hard`), written for that study
  (general study questions, no course text, no student data), with the app's system prompt.
- **Instructor AI drafts**: the V16 cloud comparison (`eval/v16-drafts/run_drafts.py --cloud --cloud-only`),
  six draft kinds of the fictional module ROB 210 (written for V16), through the app's cloud gate.

Only fictional or general text went to the hosted models (rule 6). Answer texts are kept outside the repository
(`var/y16/`); the repository has the counts (`results/hard_*.jsonl`) and the verdicts (`results/judge_*.jsonl`).
The drafts are in `eval/v16-drafts/results/drafts_y16_*.jsonl`, as for V16.

## Results

| Model | Answered | Cut off | Median time | p90 time | Median output tokens | Median reasoning tokens | Cost per answer |
|---|---|---|---|---|---|---|---|
| deepseek-flash | 12 / 12 | 0 | 13.7 s | 20.3 s | 2,734 | not reported by the Chat client | 0.0009 USD |
| gpt-6.2-sol, medium | 12 / 12 | 0 | 9.1 s | 11.7 s | 692 | 74 | 0.0079 USD |

- **Drafts**: 6 / 6 valid for both, none cut off. Median time per draft: DeepSeek 8.9 s, gpt-6.2-sol 7.4 s. The
  KC draft took 41 s and 32 s, longer than the cloud timeout of 30 s; neither failed.
- **Cost**: computed from the usage each provider reported.
  - DeepSeek V4-Flash: 0.14 USD in / 0.28 USD out per million tokens (DeepSeek's pricing page).
  - gpt-6.2-sol: 2 / 10 USD per million tokens (several third-party price lists; one source reports 12 / 60).
  - At 2 / 10, gpt-6.2-sol costs about **9 times as much per answer** (0.008 against 0.0009 USD). Its answers
    are 4 times shorter. At 12 / 60 it would be 0.047 USD, about 50 times.
  - A draft costs 0.0076 USD against 0.0008 USD.
- **Whole run**: gpt-6.2-sol 0.14 USD at the listed rate (at most 0.85 USD at 12 / 60), DeepSeek 0.015 USD, the
  OpenAI judge a few tenths of a dollar. All within Z's limit of 5 USD.

## Quality

Blind pairwise judging: the order of the two answers is random per pair, and each judge says which answer is
better or that they tie, with one sentence why (`compare.py judge`).

The same rule decides, for both models, which items are judged:
- An item is judged only when **both** models gave a complete answer: answered, not cut off at the limit, not
  empty. For the drafts, a complete answer is valid and has no call cut off.
- Otherwise the item is left out for both models and counted separately, with which side failed. The judge file
  records it as `{"id", "excluded": [labels]}`, and the summary shows a "left out" row.
- Failures and cut-offs therefore show in the results table above, not in the quality vote.
- In this run, neither model failed or was cut off on any question or draft, so all 12 + 6 items were judged.

| Judge | Long questions: DeepSeek / gpt-6.2-sol / tie | Drafts: DeepSeek / gpt-6.2-sol / tie |
|---|---|---|
| `gpt-6.1-terra` (OpenAI API) | 2 / 10 / 0 | 0 / 6 / 0 |
| Qwen3.5-9B (lab vLLM) | 10 / 2 / 0 | 3 / 3 / 0 |

The two judges agree on 4 of 12 questions and 3 of 6 drafts, so the vote alone does not settle it.

- **`gpt-6.1-terra`** gives a factual error in the losing answer as its reason in most pairs.
- **Qwen's reasons** are mostly about "more comprehensive", "more rigorous" and "more detail", and DeepSeek's
  answers are four times longer.
- **One case checked by hand (h5, Fourier series / Gibbs phenomenon)**: DeepSeek's answer says the maximum error
  "stays near 0.179 no matter how many terms you take". That is wrong: beside the jump the partial sums pass
  through 0, so the maximum error stays near 1. The overshoot (about 0.179, 9 % of the jump) is what stays.
  `gpt-6.1-terra` named this error; Qwen called the other answer incorrect.
- **Not plain self-preference**: `gpt-6.1-terra` also chose DeepSeek twice (h8, h10, for a more complete
  answer).

Reading of the evidence: gpt-6.2-sol answers hard questions more accurately and more concisely, and is faster.
But the stronger judge comes from the same vendor as the candidate. The planned independent judge (Claude
Sonnet 5.5 through OpenRouter) could not run: **the OpenRouter key in `.env` has expired**. With a new key:

```
python eval/y16-cloud-models/compare.py judge --env-file <main checkout>/.env --raw-dir <main checkout>/var/y16 \
  --judges "openrouter:anthropic/claude-sonnet-5.5,openai:gpt-6.1-terra"
python eval/y16-cloud-models/compare.py summary
```

## For Z to decide

- **Keep DeepSeek**: a tenth of the cost, slower, long answers, more factual slips on hard questions (by the
  OpenAI judge and the case checked by hand).
- **Switch the cloud model to gpt-6.2-sol** (reasoning `medium`): faster and more accurate on this set, about
  9 times the cost per answer. Either a system model connection of kind `openai_responses` with reasoning
  `medium`, or in `.env`: `CLOUD_BASE_URL=https://api.openai.com/v1`, `CLOUD_MODEL=gpt-6.2-sol`,
  `CLOUD_KIND=openai_responses`, `CLOUD_REASONING=medium`, and the key.
- Before deciding: renew the OpenRouter key and run the Sonnet judge (above), and confirm the price on OpenAI's
  own pricing page.

## Re-run

From the repository root, with `CLOUD_*` set for the model to measure (the env file, or the environment, which
wins):

```
python eval/y16-cloud-models/compare.py hard --label deepseek --in-rate 0.14 --out-rate 0.28
CLOUD_BASE_URL=https://api.openai.com/v1 CLOUD_MODEL=gpt-6.2-sol CLOUD_KIND=openai_responses \
  CLOUD_REASONING=medium CLOUD_API_KEY=<key> \
  python eval/y16-cloud-models/compare.py hard --label gpt62sol --in-rate 12 --out-rate 60 --budget 3
python eval/v16-drafts/run_drafts.py --backend backend --label y16_deepseek --cloud --cloud-only
(the same CLOUD_* as above) python eval/v16-drafts/run_drafts.py --backend backend --label y16_gpt62sol \
  --cloud --cloud-only
python eval/y16-cloud-models/compare.py judge --judges "openai:gpt-6.1-terra,vllm:Qwen3.5-9B"
python eval/y16-cloud-models/compare.py summary
```

`--budget` keeps the estimated cost within the limit, also while calls run in parallel (3 at a time):
- Before a call is sent, it reserves its worst case: an upper bound on its prompt plus the whole output limit,
  at the given rates.
- When it returns, it is settled at the usage the provider reports.
- An empty answer cut off at the limit is charged the whole limit. A failed call is charged its prompt.
- A call that does not fit beside the calls in flight waits for them. One that does not fit even alone is not
  sent, and is recorded as `"error": "budget"`.
