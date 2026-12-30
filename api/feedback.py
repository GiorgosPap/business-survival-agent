"""Feedback from the UI: each report becomes an issue in one GitHub repository.

Needs GITHUB_TOKEN and GITHUB_REPO on the server. The token never leaves it.
"""

import logging
import os
import time
from collections import deque
from typing import Annotated

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints, ValidationError

log = logging.getLogger("uvicorn.error")

# The API has no users, so everyone shares this limit.
MAX_REPORTS = 10
WINDOW_SECONDS = 600

_BLANK = {"title": "Give the feedback a title.", "description": "Say what happened."}


class Feedback(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    page: Annotated[str, StringConstraints(max_length=500)] = "/"


def feedback_router(github: httpx.AsyncClient | None = None) -> APIRouter:
    router = APIRouter()
    github = github or httpx.AsyncClient(timeout=10.0)
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPO", "").strip()
    sent: deque[float] = deque()

    def rate_limited() -> bool:
        now = time.monotonic()
        while sent and now - sent[0] >= WINDOW_SECONDS:
            sent.popleft()
        if len(sent) >= MAX_REPORTS:
            return True
        sent.append(now)
        return False

    @router.post("/feedback", status_code=201)
    async def send_feedback(request: Request) -> JSONResponse:
        # Another site can post any other content type here without a CORS preflight.
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return _error(400, "Send the feedback as JSON.")
        try:
            feedback = Feedback.model_validate_json(await request.body())
        except ValidationError as error:
            return _error(400, _invalid(error))
        if not token or not repo:
            log.error("Feedback not sent: GITHUB_TOKEN or GITHUB_REPO is not set")
            return _failed()
        if rate_limited():
            return _error(429, "Too many reports. Try again later.")

        try:
            response = await github.post(
                f"https://api.github.com/repos/{repo}/issues",
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {token}",
                    "User-Agent": "feedback-form",
                },
                json={"title": feedback.title, "body": f"Sent from: {feedback.page}\n\n{feedback.description}"},
            )
        except httpx.HTTPError as error:
            # Only the type: the message of a bad-header error contains the token.
            log.error("GitHub issue creation failed: %s", type(error).__name__)
            return _failed()
        if response.status_code != 201:
            log.error("GitHub issue creation failed: HTTP %s", response.status_code)
            return _failed()
        return JSONResponse({"issueUrl": response.json()["html_url"]}, 201)

    return router


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status)


def _failed() -> JSONResponse:
    return _error(502, "Could not send feedback. Try again.")


def _invalid(error: ValidationError) -> str:
    first = error.errors()[0]
    field = first["loc"][0] if first["loc"] else None
    if first["type"] == "string_too_long":
        return f"The {field} is too long."
    return _BLANK.get(field, "Invalid feedback.")
