import datetime as dt

import pytest
from pydantic import ValidationError

from pathfinder.ingest.base import RawPosting, parse_iso


def test_raw_posting_requires_core_fields() -> None:
    with pytest.raises(ValidationError):
        RawPosting(  # type: ignore[call-arg]  # source and raw_json omitted on purpose
            company="acme", external_id="1", title="Engineer", url="https://acme.example"
        )


def test_raw_posting_optional_fields_default_to_none() -> None:
    posting = RawPosting(
        source="greenhouse",
        company="acme",
        external_id="1",
        title="Engineer",
        url="https://acme.example/jobs/1",
        raw_json={},
    )

    assert posting.location is None
    assert posting.remote_policy is None
    assert posting.description is None
    assert posting.posted_at is None


def test_parse_iso_valid_string() -> None:
    assert parse_iso("2026-08-06T12:50:10-04:00") == dt.datetime(
        2026, 8, 6, 12, 50, 10, tzinfo=dt.timezone(dt.timedelta(hours=-4))
    )


def test_parse_iso_none_returns_none() -> None:
    assert parse_iso(None) is None
