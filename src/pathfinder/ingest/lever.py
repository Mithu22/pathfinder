import datetime as dt
from typing import Any

import httpx

from pathfinder.ingest.base import RawPosting
from pathfinder.ingest.text import html_to_text, normalize_text

URL = "https://api.lever.co/v0/postings/{token}"


def fetch(company: str, token: str) -> list[RawPosting]:
    response = httpx.get(URL.format(token=token), timeout=10.0)
    response.raise_for_status()
    postings: list[dict[str, Any]] = response.json()
    return [_parse(company, posting) for posting in postings]


def _parse(company: str, posting: dict[str, Any]) -> RawPosting:
    return RawPosting(
        source="lever",
        company=company,
        external_id=str(posting["id"]),
        title=posting["text"],
        location=(posting.get("categories") or {}).get("location"),
        description=_description(posting),
        url=posting["hostedUrl"],
        posted_at=_parse_epoch_ms(posting.get("createdAt")),
        raw_json=posting,
    )


def _description(posting: dict[str, Any]) -> str | None:
    # Lever splits a posting into three parts, and descriptionPlain is only the
    # intro. The requirements live in `lists` (HTML, one entry per heading), and
    # the closing culture/benefits text is in `additional`.
    sections = [
        normalize_text(posting.get("descriptionPlain")) or html_to_text(posting.get("description"))
    ]
    for item in posting.get("lists") or []:
        body = html_to_text(item.get("content"))
        heading = normalize_text(item.get("text"))
        sections.append(f"{heading}\n{body}" if heading and body else body)
    sections.append(
        normalize_text(posting.get("additionalPlain")) or html_to_text(posting.get("additional"))
    )
    return "\n\n".join(s for s in sections if s) or None


def _parse_epoch_ms(value: int | None) -> dt.datetime | None:
    # Lever's createdAt is epoch milliseconds, not ISO — the one field SOURCES.md
    # flags as silently producing garbage timestamps if copied over as-is.
    return dt.datetime.fromtimestamp(value / 1000, tz=dt.UTC) if value else None
