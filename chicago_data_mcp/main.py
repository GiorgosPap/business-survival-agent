"""Runs chicago-data-mcp over streamable HTTP, for `docker compose up` (#28)."""

import uvicorn

from chicago_data_mcp.config import Settings
from chicago_data_mcp.server import build_app


def main() -> None:
    settings = Settings()
    app = build_app(settings).streamable_http_app(host=settings.host)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
