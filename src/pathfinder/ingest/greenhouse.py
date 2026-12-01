from typing import Any

import httpx

from pathfinder.ingest.base import RawPosting, parse_iso
from pathfinder.ingest.text import escaped_html_to_text

URL = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"


def fetch(company: str, token: str) -> list[RawPosting]:
    response = httpx.get(URL.format(token=token), params={"content": "true"}, timeout=10.0)
    response.raise_for_status()
    jobs: list[dict[str, Any]] = response.json()["jobs"]
    return [_parse(company, job) for job in jobs]


def _parse(company: str, job: dict[str, Any]) -> RawPosting:
    return RawPosting(
        source="greenhouse",
        company=company,
        external_id=str(job["id"]),
        title=job["title"],
        location=(job.get("location") or {}).get("name"),
        description=escaped_html_to_text(job.get("content")),
        url=job["absolute_url"],
        posted_at=parse_iso(job.get("first_published")),
        raw_json=job,
    )
