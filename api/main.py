"""Serves the Runs API on the real Harness: `uv run uvicorn api.main:app --factory --port 8000`."""

import logging

from fastapi import FastAPI

from api._internal.app import create_app
from harness import Config, Harness

# Uvicorn sets up only its own loggers, so an info line on another logger is not shown.
log = logging.getLogger("uvicorn.error")


def app() -> FastAPI:
    config = Config()
    log.info("Harness: %s", config.summary())
    return create_app(Harness(config))
