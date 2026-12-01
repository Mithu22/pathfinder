from typing import Any

import httpx
from sqlalchemy import func, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from pathfinder.config import get_settings
from pathfinder.db import get_session
from pathfinder.ingest import ashby, greenhouse, lever
from pathfinder.ingest.base import Fetcher, RawPosting
from pathfinder.ingest.targets import TARGETS
from pathfinder.models import Posting

FETCHERS: dict[str, Fetcher] = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
}

_KEY_COLUMNS = ("source", "company", "external_id")
_COUNT_KEYS = ("inserted", "updated", "unchanged", "errored", "closed", "reopened")


def run() -> dict[str, int]:
    settings = get_settings()
    totals = {"fetched": 0, "fetch_failed": 0, **dict.fromkeys(_COUNT_KEYS, 0)}
    pending = 0

    with get_session() as session:
        for target in TARGETS:
            try:
                postings = FETCHERS[target.ats](target.company, target.token)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                print(f"{target.company}: FAILED to fetch ({target.ats}) — {exc}")
                totals["fetch_failed"] += 1
                continue

            counts = dict.fromkeys(_COUNT_KEYS, 0)
            for posting in postings:
                try:
                    with session.begin_nested():
                        outcome = _upsert(session, posting)
                except SQLAlchemyError as exc:
                    counts["errored"] += 1
                    print(f"{target.company}: failed to write {posting.external_id} — {exc}")
                    continue

                counts[outcome or "unchanged"] += 1
                pending += 1
                if pending >= settings.ingest_batch_size:
                    session.commit()
                    pending = 0

            # Only reached after a successful fetch: a failed one `continue`s above,
            # so its postings are never mistaken for closed.
            open_count = 0 if postings else _open_count(session, target.ats, target.company)
            if should_sweep(len(postings), open_count):
                seen_ids = [posting.external_id for posting in postings]
                counts["closed"], counts["reopened"] = _sweep(
                    session, target.ats, target.company, seen_ids
                )
            else:
                print(
                    f"{target.company}: fetch returned 0 postings but {open_count} are open — "
                    "not closing them (likely a board/token problem, not every job closing)"
                )

            print(
                f"{target.company}: {len(postings)} fetched — "
                f"{counts['inserted']} new, {counts['updated']} updated, "
                f"{counts['unchanged']} unchanged, {counts['errored']} errored, "
                f"{counts['closed']} closed, {counts['reopened']} reopened"
            )
            totals["fetched"] += len(postings)
            for key in _COUNT_KEYS:
                totals[key] += counts[key]

    return totals


def _upsert(session: Session, posting: RawPosting) -> str | None:
    """Returns "inserted", "updated", or None (row already matched, nothing changed)."""
    values: dict[str, Any] = posting.model_dump()
    non_key_cols = [col for col in values if col not in _KEY_COLUMNS]

    insert_stmt = pg_insert(Posting).values(**values)
    upsert_stmt = insert_stmt.on_conflict_do_update(
        index_elements=list(_KEY_COLUMNS),
        set_={
            **{col: insert_stmt.excluded[col] for col in non_key_cols},
            "updated_at": func.now(),
        },
        # Skip the write entirely (and RETURNING below) when nothing actually
        # differs — otherwise every re-run would report every posting as "updated".
        where=or_(
            *(
                Posting.__table__.c[col].is_distinct_from(insert_stmt.excluded[col])
                for col in non_key_cols
            )
        ),
    )
    # Postgres system column: true when this row was a fresh INSERT rather than
    # a conflict that went through DO UPDATE.
    returning_stmt: Any = upsert_stmt.returning(literal_column("(xmax = 0)"))

    row = session.execute(returning_stmt).first()
    if row is None:
        return None
    return "inserted" if row[0] else "updated"


def should_sweep(fetched: int, open_count: int) -> bool:
    """Whether a fetch is trustworthy enough to close postings it didn't return.

    An empty fetch for a company with open postings is far more likely a broken
    board or token than every job closing at once, so it closes nothing.
    """
    return fetched > 0 or open_count == 0


def _open_count(session: Session, source: str, company: str) -> int:
    stmt = select(func.count()).where(
        Posting.source == source, Posting.company == company, Posting.closed_at.is_(None)
    )
    return session.execute(stmt).scalar_one()


def _sweep(session: Session, source: str, company: str, seen_ids: list[str]) -> tuple[int, int]:
    """Mark this company's postings seen or closed. Returns (closed, reopened).

    A fetch returns a board's complete live list, so anything of this company's
    missing from it has been taken down. Scoped to (source, company) because a
    posting can only be judged missing against its own board.
    """
    in_board = (Posting.source == source, Posting.company == company)
    seen = Posting.external_id.in_(seen_ids)
    # No ORM objects are loaded, so skip syncing the session with the UPDATEs.
    no_sync = {"synchronize_session": False}

    reopened = session.execute(
        update(Posting)
        .where(*in_board, seen, Posting.closed_at.is_not(None))
        .values(closed_at=None)
        .returning(Posting.id),
        execution_options=no_sync,
    ).all()
    session.execute(
        update(Posting).where(*in_board, seen).values(last_seen_at=func.now()),
        execution_options=no_sync,
    )
    closed = session.execute(
        update(Posting)
        .where(*in_board, ~seen, Posting.closed_at.is_(None))
        .values(closed_at=func.now())
        .returning(Posting.id),
        execution_options=no_sync,
    ).all()
    return len(closed), len(reopened)


def main() -> None:
    totals = run()
    print(
        f"done — {totals['fetched']} fetched across {len(TARGETS)} targets: "
        f"{totals['inserted']} new, {totals['updated']} updated, "
        f"{totals['unchanged']} unchanged, {totals['errored']} errored, "
        f"{totals['closed']} closed, {totals['reopened']} reopened"
    )
