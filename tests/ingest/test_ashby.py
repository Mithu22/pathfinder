from typing import Any

import httpx
import pytest

from pathfinder.ingest import ashby
from pathfinder.ingest.ashby import _parse, _remote_policy

JOB: dict[str, Any] = {
    "id": "job-1",
    "title": "Staff Software Engineer",
    "location": "New York City",
    "workplaceType": "Hybrid",
    "descriptionPlain": "Plain description",
    "descriptionHtml": "<p>HTML description</p>",
    "jobUrl": "https://jobs.ashbyhq.com/acme/job-1",
    "publishedAt": "2026-06-15T18:18:57.706Z",
}


def test_parse_maps_core_fields() -> None:
    posting = _parse("acme", JOB)

    assert posting.source == "ashby"
    assert posting.company == "acme"
    assert posting.external_id == "job-1"
    assert posting.title == "Staff Software Engineer"
    assert posting.location == "New York City"
    assert posting.remote_policy == "Hybrid"
    assert posting.description == "Plain description"
    assert posting.url == "https://jobs.ashbyhq.com/acme/job-1"
    assert posting.posted_at is not None
    assert posting.raw_json == JOB


def test_parse_falls_back_to_html_description_as_text() -> None:
    posting = _parse("acme", {**JOB, "descriptionPlain": None})

    assert posting.description == "HTML description"


def test_remote_policy_prefers_workplace_type() -> None:
    assert _remote_policy({"workplaceType": "Remote", "isRemote": False}) == "Remote"


def test_remote_policy_falls_back_to_is_remote_true() -> None:
    assert _remote_policy({"isRemote": True}) == "remote"


def test_remote_policy_falls_back_to_is_remote_false() -> None:
    assert _remote_policy({"isRemote": False}) == "not remote"


def test_remote_policy_none_when_neither_present() -> None:
    assert _remote_policy({}) is None


def test_fetch_unwraps_jobs_list(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("GET", "https://api.ashbyhq.com/posting-api/job-board/acme")
    response = httpx.Response(200, json={"jobs": [JOB]}, request=request)

    def fake_get(*args: object, **kwargs: object) -> httpx.Response:
        return response

    monkeypatch.setattr(httpx, "get", fake_get)

    postings = ashby.fetch("acme", "acme")

    assert len(postings) == 1
    assert postings[0].remote_policy == "Hybrid"
