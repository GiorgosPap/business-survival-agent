# Using Claude or OpenAI instead of local Ollama

Each role can use another provider. Ollama stays the default.

## How

1. Write `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` in `.env`.
2. Name the model for one role or both, and start the API:

   ```
   GATHER_FACTS_MODEL=anthropic:claude-haiku-5-5 WRITE_ANSWER_MODEL=anthropic:claude-sonnet-5-6 \
     uv run --env-file .env uvicorn api.main:app --factory --port 8000
   ```

- The name is `provider:model`, as in LangChain's `init_chat_model`. The Ollama options (`num_ctx`, `num_predict`, `reasoning`) are not sent to other providers, so `WRITE_ANSWER_REASONING` has no effect on them.
- The questions and the tool results go to the provider.
- With no `OPENAI_API_KEY`, the API does not start. With no `ANTHROPIC_API_KEY`, it starts, and each Run ends as `model_error`.

## Cost

USD per 1M tokens, from the providers' own pages on 2026-12-23:

| Model | Input | Output |
|---|---|---|
| `ollama:*` | $0 | $0 |
| `anthropic:claude-haiku-5-5` | $0.10 | $0.50 |
| `anthropic:claude-sonnet-5-6` | $2.00 | $10.00 |
| `anthropic:claude-opus-5-6` | $4.00 | $20.00 |
| `openai:gpt-6-luna` | $0.10 | $0.50 |
| `openai:gpt-5.4-mini` | $0.75 | $4.50 |
| `openai:gpt-6.3-astra` | $8.00 | $40.00 |

A Run stops when it passes $0.50. For this, the harness needs the price of the model: `USD_PER_MTOK` in `harness/_internal/budget.py`. A hosted model that is not in it stops the start-up. To use one, add its price there.

## Recommendation

- `gather_facts` is called often and needs no deep reasoning: use `claude-haiku-5-5` or `gpt-6-luna`.
- `write_answer` runs once per Run and gains more from quality: use `claude-sonnet-5-6`.

## Sources

- [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing)
