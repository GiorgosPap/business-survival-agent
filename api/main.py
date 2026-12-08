"""Serves the Runs API on the real Harness: `uv run uvicorn api.main:app --factory --port 8000`."""

from fastapi import FastAPI

from api.app import create_app
from harness import Config, Harness


def app() -> FastAPI:
    return create_app(Harness(Config()))
