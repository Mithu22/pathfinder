import datetime as dt
from typing import Any

import httpx
import pytest

from pathfinder.ingest import lever
from pathfinder.ingest.lever import _parse, _parse_epoch_ms

POSTING: dict[str, Any] = {
    "id": "abc-123",
    "text": "General Counsel",
    "categories": {"location": "Berkeley"},
    "descriptionPlain": "Plain text description",
    "description": "<p>HTML description</p>",
    "hostedUrl": "https://jobs.lever.co/acme/abc-123",
    "createdAt": 1735689600000,
}


def test_parse_maps_core_fields() -> None:
    posting = _parse("acme", POSTING)

    assert posting.source == "lever"
    assert posting.company == "acme"
    assert posting.external_id == "abc-123"
    assert posting.title == "General Counsel"
    assert posting.location == "Berkeley"
    assert posting.description == "Plain text description"
    assert posting.url == "https://jobs.lever.co/acme/abc-123"
    assert posting.raw_json == POSTING


def test_parse_falls_back_to_html_description_as_text() -> None:
    posting = _parse("acme", {**POSTING, "descriptionPlain": None})

    assert posting.description == "HTML description"


def test_parse_appends_lists_and_additional_to_description() -> None:
    posting = _parse(
        "acme",
        {
            **POSTING,
            "lists": [{"text": "Requirements", "content": "<li>Python</li><li>SQL</li>"}],
            "additionalPlain": "Benefits blurb",
        },
    )

    assert posting.description == (
        "Plain text description\n\nRequirements\n- Python\n- SQL\n\nBenefits blurb"
    )


def test_parse_epoch_ms_converts_to_exact_utc_datetime() -> None:
    # 1735689600000 ms == 2025-01-01T00:00:00Z
    assert _parse_epoch_ms(1735689600000) == dt.datetime(2025, 1, 1, tzinfo=dt.UTC)


def test_parse_epoch_ms_none_returns_none() -> None:
    assert _parse_epoch_ms(None) is None


def test_fetch_reads_bare_top_level_list(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("GET", "https://api.lever.co/v0/postings/acme")
    response = httpx.Response(200, json=[POSTING], request=request)

    def fake_get(*args: object, **kwargs: object) -> httpx.Response:
        return response

    monkeypatch.setattr(httpx, "get", fake_get)

    postings = lever.fetch("acme", "acme")

    assert len(postings) == 1
    assert postings[0].title == "General Counsel"
