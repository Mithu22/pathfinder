import datetime as dt
from typing import Any, Protocol

from pydantic import BaseModel


class RawPosting(BaseModel):
    source: str
    company: str
    external_id: str
    title: str
    location: str | None = None
    remote_policy: str | None = None
    description: str | None = None
    url: str
    posted_at: dt.datetime | None = None
    raw_json: dict[str, Any]


class Fetcher(Protocol):
    def __call__(self, company: str, token: str) -> list[RawPosting]: ...


def parse_iso(value: str | None) -> dt.datetime | None:
    return dt.datetime.fromisoformat(value) if value else None
