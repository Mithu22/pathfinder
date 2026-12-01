from typing import Any

import httpx

from pathfinder.ingest.base import RawPosting, parse_iso
from pathfinder.ingest.text import html_to_text, normalize_text

URL = "https://api.ashbyhq.com/posting-api/job-board/{token}"


def fetch(company: str, token: str) -> list[RawPosting]:
    response = httpx.get(URL.format(token=token), timeout=10.0)
    response.raise_for_status()
    jobs: list[dict[str, Any]] = response.json()["jobs"]
    return [_parse(company, job) for job in jobs]


def _parse(company: str, job: dict[str, Any]) -> RawPosting:
    return RawPosting(
        source="ashby",
        company=company,
        external_id=str(job["id"]),
        title=job["title"],
        location=job.get("location"),
        remote_policy=_remote_policy(job),
        description=(
            normalize_text(job.get("descriptionPlain")) or html_to_text(job.get("descriptionHtml"))
        ),
        url=job["jobUrl"],
        posted_at=parse_iso(job.get("publishedAt")),
        raw_json=job,
    )


def _remote_policy(job: dict[str, Any]) -> str | None:
    if job.get("workplaceType"):
        return str(job["workplaceType"])
    if job.get("isRemote") is not None:
        return "remote" if job["isRemote"] else "not remote"
    return None
