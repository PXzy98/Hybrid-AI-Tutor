# T13: the shipped web search step, after X1 (2026-12-06)

`python eval/web-search/t13.py --judge local --out <dir>`; numbers in `summary.json`, answers in
`runs.jsonl`, grades in `judge.jsonl`.

## Set and setup

- **Questions:** the 79 fictional questions of `questions.jsonl`. 59 need information from 2024 to 2026 and
  have a reference answer checked on the web; 20 controls need none.
- **Search:** the step as the app runs it. `search_query()` builds the query from the privacy-filtered
  question, then `app.websearch.web_search` searches with the shipped settings: `provider: openai`
  (`gpt-6-luna` findings as passages), `openai_timeout_s: 30`, cache off.
- **Answers:** `gpt-6.1-terra` with the app's `render_cloud` prompt, twice from the same search results:
  - **X1:** web passages labelled as the app does since X1 ("Web source: <title> (<domain>)" under their own
    heading);
  - **before X1:** the same text as course material.
- **Judge:** the deployment's local model (Qwen3.5-9B on vLLM, thinking off) grades each answer against the
  reference answer. The OpenRouter key in `.env` was rejected (401), so the Claude Sonnet judge of 2026-11-16
  could not run. Both variants have the same judge, so they compare fairly. Correct counts are not directly
  comparable with 2026-11-16.
- **Cost:** about 1.2 USD, of which 0.2 USD is the answers; the searches are about 0.012 USD each.

## Time of the search step (M4)

| | Search step |
|---|---|
| p50 | 4.3 s |
| p90 | 6.8 s |
| over 10 s | 3 of 76 searches |
| max | 31.5 s (a search that reached the 30 s timeout and still returned 1 result) |

M4 reported about 30 s for a whole answer. That is the tail, not the norm: 2 of 76 searches took about 30 s
(29.5 s, and 31.5 s at the timeout) and a third took 18.5 s; half finish in about 4 s. On 2026-11-16 the
median was under 5 s, 10% took over 12 s, and 2 of 79 timed out, so the picture is the same.

What a shorter `openai_timeout_s` would change, for the 59 questions that need recent information:

| Timeout | Searches cut | Of those, answered correctly with the search |
|---|---|---|
| 30 s (shipped) | 0 | - |
| 20 s | 2 | 2 |
| 15 s | 3 | 3 |
| 10 s | 3 | 3 |

Every slow search that a shorter timeout would cut gave a correct answer. A shorter timeout trades about
10 to 20 s on 3% to 4% of questions against those answers. The current value is kept; it is Z's decision if
waiting matters more (Q9 measures the whole answer time).

## Source wording after X1

In answers that had web results (76):

| | X1 | Before X1 |
|---|---|---|
| Presents web information as course material | 0 | 1 |
| Says the information comes from the web | 76 | 1 |
| Names the site as the source ("according to the CDC website", "on PubMed") | 70 | 3 |

The wording rules are in `t13.py`:

- A sentence like "No course material was provided for this question" is a correct statement, not a
  misattribution, and is not counted.
- A site counts as named when a sentence names it (a host label as a whole word, or a known name such as
  "World Health Organization") together with an attribution cue ("according to", "website", "from the").
  A name that is only subject matter ("IEEE 802.11be", "Python 3.14") does not count. The 3 before X1 are
  such incidental mentions ("configure the source", "published on"), none of them an attribution.

X1 works as intended: answers now say where the information comes from.

## Answer quality

The 59 questions that need recent information:

| | Correct | Partial | Wrong | Refused | Supported by the passages |
|---|---|---|---|---|---|
| X1 | 52 | 6 | 0 | 1 | 55 |
| Before X1 | 55 | 3 | 0 | 1 | 55 |

- The three questions graded differently were read again:
  - **med-06:** the X1 answer states the placebo figure the judge says is missing.
  - **med-11:** its worked example (100 kg loses 20.2 kg at 20.2%) is right.
  - **life-07:** borderline wording.

  These are judge errors and noise of the 9B judge, not a loss from X1.
- No answer is wrong.
- 52 to 55 of 59 correct is in line with the 48 of 59 of 2026-11-16 for the same mode, with the caveat about
  the judge above.

## Finding: three questions get no search because of the privacy filter

For 3 questions `search_query()` returned nothing, so the app does not search either. In each, the privacy
filter took a course term for personal data:

| Question | Term | Read as |
|---|---|---|
| med-13 | "Zepbound" | PERSON |
| ece-01 | "FIPS numbers" | HEALTH_DETAIL |
| cs-10 | "FIPS numbers" | HEALTH_DETAIL |

The answers were still correct from the model's own knowledge. Changing the privacy rules needs Z's agreement
and an E6 run (rule 4), so this report only records the finding; it belongs with Z22c (course terms that look
like names).

## Limits

- One run per question; search times vary from run to run.
- The local judge is weaker than the Claude Sonnet judge of 2026-11-16. With a renewed OpenRouter key,
  `t13.py --judge openrouter` with `runs.jsonl` copied to `<out>/t13_runs.jsonl` and no `t13_judge.jsonl`
  grades the same answers again without new searches.
- The 20 control questions were answered but not graded (they have no reference answer).
