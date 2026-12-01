from typing import Any

import httpx
import pytest

from pathfinder.ingest import greenhouse
from pathfinder.ingest.greenhouse import _parse

JOB: dict[str, Any] = {
    "id": 123,
    "title": "Backend Engineer",
    "location": {"name": "Remote - US"},
    "content": "&lt;p&gt;Do backend things&lt;/p&gt;",
    "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/123",
    "first_published": "2026-08-06T12:50:10-04:00",
}


def test_parse_maps_core_fields() -> None:
    posting = _parse("acme", JOB)

    assert posting.source == "greenhouse"
    assert posting.company == "acme"
    assert posting.external_id == "123"
    assert posting.title == "Backend Engineer"
    assert posting.location == "Remote - US"
    assert posting.description == "Do backend things"
    assert posting.url == "https://job-boards.greenhouse.io/acme/jobs/123"
    assert posting.posted_at is not None
    assert posting.raw_json == JOB


def test_parse_handles_missing_location_and_date() -> None:
    job = {**JOB, "location": None, "first_published": None}

    posting = _parse("acme", job)

    assert posting.location is None
    assert posting.posted_at is None


def test_fetch_unwraps_jobs_list(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("GET", "https://boards-api.greenhouse.io/v1/boards/acme/jobs")
    response = httpx.Response(200, json={"jobs": [JOB]}, request=request)

    def fake_get(*args: object, **kwargs: object) -> httpx.Response:
        return response

    monkeypatch.setattr(httpx, "get", fake_get)

    postings = greenhouse.fetch("acme", "acme")

    assert len(postings) == 1
    assert postings[0].title == "Backend Engineer"
