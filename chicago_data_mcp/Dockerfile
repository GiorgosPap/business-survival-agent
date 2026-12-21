FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /usr/local/bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY contracts/ contracts/
COPY agent/ agent/
COPY api/ api/
COPY harness/ harness/
COPY chicago_data_mcp/ chicago_data_mcp/

RUN uv sync --locked --no-dev

EXPOSE 8001

CMD ["uv", "run", "python", "-m", "chicago_data_mcp.main"]
