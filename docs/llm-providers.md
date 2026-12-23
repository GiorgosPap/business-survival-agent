# Using Claude or OpenAI instead of local Ollama

The harness already supports swapping providers per role — no code change needed, just env vars and a dependency.

## How

- `harness/config.py` reads `GATHER_FACTS_MODEL` / `WRITE_ANSWER_MODEL` and passes anything not prefixed `ollama:` straight to LangChain's `init_chat_model("provider:model")`. Ollama's `num_ctx`/`num_predict` kwargs are dropped automatically for other providers.
- Add the provider's LangChain package to `pyproject.toml` (not currently listed): `langchain-anthropic` and/or `langchain-openai`.
- Set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` in the environment.
- Example:
  ```
  GATHER_FACTS_MODEL=anthropic:claude-haiku-5-5
  WRITE_ANSWER_MODEL=anthropic:claude-sonnet-5-5
  ```

**Gotcha:** `Limits.price()` (in `harness/_internal/budget.py`) returns `$0` for any model string not also added to `usd_per_mtok`. Spend tracking against the `cost_usd=0.50`/run budget silently reports $0 until that map is populated with the exact model string and its per-token price.

## Cost — per 1M tokens, input / output

| Provider | Model | Input | Output | Notes |
|---|---|---|---|---|
| Local (current) | Ollama / qwen3.5:9b | $0 | $0 | your hardware's electricity + GPU wear only |
| Anthropic | Haiku 5.5 | $0.10 | $0.50 | cheapest Claude, good tool-caller fit |
| Anthropic | Sonnet 5.5 | $2.00 | $10.00 | default-quality tier |
| Anthropic | Opus 5.5 | $4.00 | $20.00 | highest quality |
| OpenAI | GPT-5-nano | ~$0.05 | ~$0.40 | third-party pricing trackers, not OpenAI's own page |
| OpenAI | GPT-5-mini | ~$0.25 | ~$2.00 | same caveat |
| OpenAI | GPT-5.5 | $2.50–5.00 | $15–30 | sources disagreed — verify directly |

The Anthropic numbers came from Anthropic's own current pricing table (cached 2026-11-03). The OpenAI numbers came back inconsistent between two web searches of third-party trackers — check https://platform.openai.com/docs/pricing before budgeting against them.

## Recommendation for this project's two roles

- `gather_facts` is called often and needs no deep reasoning → `claude-haiku-5-5` or `gpt-5-mini` is cheap enough to run per-request.
- `write_answer` runs once per Run and benefits more from quality → `claude-sonnet-5-5` is an affordable step up from Ollama without Opus-tier cost.

Given the $0.50/run `cost_usd` limit, Haiku/mini-tier models leave headroom for dozens of tool calls per run; Sonnet-tier is still affordable for a single final-answer call.

## Sources

- [OpenAI API Pricing](https://openai.com/api/pricing/)
- [Flagship models — developers.openai.com](https://developers.openai.com/api/docs/pricing)
- [GPT-5.2 Pricing — anotherwrapper.com](https://anotherwrapper.com/llm-pricing/gpt-5.2-2025-12-11)
- [GPT-5.5 Pricing — anotherwrapper.com](https://anotherwrapper.com/llm-pricing/gpt-5.5)
- [OpenAI API Pricing Guide 2026 — aipricing.guru](https://www.aipricing.guru/blog/openai-api-pricing-guide-2026/)
