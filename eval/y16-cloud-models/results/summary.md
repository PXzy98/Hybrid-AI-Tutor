| Model | Answered | Cut off at limit | Failed | Median s | p90 s | Median output tokens | Median reasoning tokens | Cost per answer (USD) |
|---|---|---|---|---|---|---|---|---|
| deepseek-flash (openai_compat, reasoning default) | 12 / 12 | 0 | 0 | 13.7 | 20.3 | 2734 | not reported | 0.0009 |
| gpt-6.2-sol (openai_responses, reasoning medium) | 12 / 12 | 0 | 0 | 9.1 | 11.7 | 692 | 74 | 0.0472 |

| Judge (hard, 12 pairs) | deepseek better | gpt62sol better | tie | failed |
|---|---|---|---|---|
| openrouter:anthropic/claude-sonnet-5.5 | 11 | 1 | 0 | 0 |
| openai:gpt-6.1-terra | 2 | 10 | 0 | 0 |
| vllm:Qwen3.5-9B | 10 | 2 | 0 | 0 |
| openrouter:anthropic/claude-sonnet-5.5 and openai:gpt-6.1-terra agree | 3 / 12 | | | |
| openrouter:anthropic/claude-sonnet-5.5 and vllm:Qwen3.5-9B agree | 9 / 12 | | | |
| openai:gpt-6.1-terra and vllm:Qwen3.5-9B agree | 4 / 12 | | | |

| Judge (drafts, 6 pairs) | deepseek better | gpt62sol better | tie | failed |
|---|---|---|---|---|
| openrouter:anthropic/claude-sonnet-5.5 | 1 | 5 | 0 | 0 |
| openai:gpt-6.1-terra | 0 | 6 | 0 | 0 |
| vllm:Qwen3.5-9B | 3 | 3 | 0 | 0 |
| openrouter:anthropic/claude-sonnet-5.5 and openai:gpt-6.1-terra agree | 5 / 6 | | | |
| openrouter:anthropic/claude-sonnet-5.5 and vllm:Qwen3.5-9B agree | 4 / 6 | | | |
| openai:gpt-6.1-terra and vllm:Qwen3.5-9B agree | 3 / 6 | | | |

Drafts y16_deepseek: 6 / 6 valid, median 8.9 s, 0 cut off

Drafts y16_gpt62sol: 6 / 6 valid, median 7.4 s, 0 cut off
