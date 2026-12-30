import json
import logging

import httpx
import pytest

from api import create_app

ISSUE_URL = "https://github.com/owner/repo/issues/7"
REPORT = {"title": " Map is blank ", "description": "No tiles.", "page": "/about"}
TOKEN = "secret-token"


@pytest.fixture(autouse=True)
def github_settings(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    monkeypatch.setenv("GITHUB_REPO", "owner/repo")


class GitHub:
    """Records each request and answers it with `answer`, or raises it."""

    def __init__(self, answer: httpx.Response | Exception | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self._answer = answer or httpx.Response(201, json={"html_url": ISSUE_URL})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self._answer, Exception):
            raise self._answer
        return self._answer


def client_for(github: GitHub) -> httpx.AsyncClient:
    # The Harness is used only when the server starts and for Runs, neither of which happens here.
    app = create_app(harness=None, github=httpx.AsyncClient(transport=httpx.MockTransport(github)))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://api")


async def test_a_report_becomes_one_issue_and_returns_its_link():
    github = GitHub()
    async with client_for(github) as client:
        reply = await client.post("/feedback", json=REPORT)

    assert (reply.status_code, reply.json()) == (201, {"issueUrl": ISSUE_URL})
    [request] = github.requests
    assert (request.method, str(request.url)) == ("POST", "https://api.github.com/repos/owner/repo/issues")
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert json.loads(request.content) == {"title": "Map is blank", "body": "Sent from: /about\n\nNo tiles."}


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (REPORT | {"title": "  "}, "Give the feedback a title."),
        (REPORT | {"description": "\n"}, "Say what happened."),
        ({"description": "No tiles."}, "Give the feedback a title."),
        (REPORT | {"title": "x" * 201}, "The title is too long."),
        (REPORT | {"page": 3}, "Invalid feedback."),
        ([], "Invalid feedback."),
    ],
)
async def test_invalid_feedback_is_refused_without_a_github_call(body, error):
    github = GitHub()
    async with client_for(github) as client:
        reply = await client.post("/feedback", json=body)

    assert (reply.status_code, reply.json()) == (400, {"error": error})
    assert github.requests == []


@pytest.mark.parametrize(
    ("content", "content_type"), [("{not json", "application/json"), (json.dumps(REPORT), "text/plain")]
)
async def test_a_body_that_is_not_json_is_refused_without_a_github_call(content, content_type):
    github = GitHub()
    async with client_for(github) as client:
        reply = await client.post("/feedback", content=content, headers={"Content-Type": content_type})

    assert reply.status_code == 400
    assert github.requests == []


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(401, json={"message": "Bad credentials"}),
        httpx.ReadTimeout("timed out"),
        httpx.LocalProtocolError(f"Illegal header value b'Bearer {TOKEN}'"),
    ],
    ids=["refused", "timeout", "bad header"],
)
async def test_a_github_failure_is_a_502_that_never_shows_the_token(answer, caplog):
    with caplog.at_level(logging.INFO):
        async with client_for(GitHub(answer)) as client:
            reply = await client.post("/feedback", json=REPORT)

    assert (reply.status_code, reply.json()) == (502, {"error": "Could not send feedback. Try again."})
    assert "GitHub issue creation failed" in caplog.text
    assert TOKEN not in caplog.text


@pytest.mark.parametrize("name", ["GITHUB_TOKEN", "GITHUB_REPO"])
async def test_a_missing_setting_is_a_502_without_a_github_call(name, monkeypatch, caplog):
    monkeypatch.delenv(name)
    github = GitHub()
    async with client_for(github) as client:
        reply = await client.post("/feedback", json=REPORT)

    assert reply.status_code == 502
    assert github.requests == []
    assert "GITHUB_TOKEN or GITHUB_REPO is not set" in caplog.text


async def test_repeated_reports_reach_the_limit_until_the_window_passes(monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.monotonic", lambda: now)
    github = GitHub()
    async with client_for(github) as client:
        statuses = [(await client.post("/feedback", json=REPORT)).status_code for _ in range(11)]
        now += 600
        later = await client.post("/feedback", json=REPORT)

    assert statuses == [201] * 10 + [429]
    assert later.status_code == 201
    assert len(github.requests) == 11
