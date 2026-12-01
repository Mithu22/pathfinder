"""pathfinder-extract: extract requirements for open postings and store them.

A posting is (re-)extracted when it has no stored result, or its text changed since
the stored one. Failures are recorded and retried on later runs, up to MAX_ATTEMPTS.
--dry-run shows what would run and an estimated cost; --limit caps the number of calls.
"""

import argparse
import datetime as dt
import hashlib
import io
import sys

import anthropic
from sqlalchemy import select

from pathfinder.config import get_settings
from pathfinder.db import get_session
from pathfinder.extract.extractor import (
    MODEL,
    ExtractionError,
    extract_requirements,
    posting_to_text,
)
from pathfinder.models import Posting, PostingRequirements
from pathfinder.profile import load_profile
from pathfinder.report import StepReport, fits_budget

MAX_ATTEMPTS = 3
# US dollars per million input / output tokens. Anthropic list prices as of 2026-11;
# check the pricing page or the Console if computed costs look off.
PRICES = {"claude-opus-5": (5.00, 25.00), "claude-sonnet-5": (2.00, 10.00)}
# Cache writes cost 1.25x the input price; cache reads 0.1x (5-minute cache).
CACHE_WRITE_MULTIPLIER = 1.25
CACHE_READ_MULTIPLIER = 0.1
# Tokens per posting for --dry-run estimates, measured on the 2026-11-05 run of 385
# title-filtered postings: the cached prefix is 8,893 tokens, the rest is the posting.
ESTIMATED_UNCACHED_INPUT = 1_850
ESTIMATED_CACHE_READ = 8_893
ESTIMATED_OUTPUT = 670


def content_hash(posting: Posting) -> str:
    """Fingerprint of exactly the text Claude reads for this posting."""
    return hashlib.sha256(posting_to_text(posting).encode("utf-8")).hexdigest()


def needs_extraction(existing: PostingRequirements | None, current_hash: str, force: bool) -> bool:
    if force or existing is None:
        return True
    if existing.requirements is not None and existing.content_hash == current_hash:
        return False  # stored result is for this exact text
    return existing.attempts < MAX_ATTEMPTS


def cost_usd(
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    model: str = MODEL,
) -> float:
    price_in, price_out = PRICES[model]
    return (
        input_tokens * price_in
        + cache_write_tokens * price_in * CACHE_WRITE_MULTIPLIER
        + cache_read_tokens * price_in * CACHE_READ_MULTIPLIER
        + output_tokens * price_out
    ) / 1_000_000


def estimated_cost_each() -> float:
    return cost_usd(ESTIMATED_UNCACHED_INPUT, ESTIMATED_OUTPUT, ESTIMATED_CACHE_READ)


def run(limit: int | None, dry_run: bool, force: bool, budget: float | None = None) -> StepReport:
    """budget: stop before a call that would take this run's spending above it (dollars)."""
    with get_session() as session:
        target_roles = load_profile().target_roles
        open_postings = session.scalars(
            select(Posting).where(Posting.closed_at.is_(None)).order_by(Posting.id)
        ).all()
        postings = [p for p in open_postings if target_roles.title_matches(p.title)]
        stored = {r.posting_id: r for r in session.scalars(select(PostingRequirements))}
        todo = [
            (posting, digest)
            for posting in postings
            if needs_extraction(stored.get(posting.id), digest := content_hash(posting), force)
        ]
        print(
            f"{len(open_postings)} open postings · {len(open_postings) - len(postings)} "
            f"skipped by title · {len(todo)} of {len(postings)} need extraction"
        )
        if limit is not None:
            todo = todo[:limit]
        if dry_run:
            est = estimated_cost_each() * len(todo)
            print(f"dry run: would extract {len(todo)}, estimated ~${est:.2f} with {MODEL}")
            return StepReport(cost=est, detail=f"would extract {len(todo)}")

        client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key)
        done = failed = postponed = tokens_in = tokens_out = cache_read = cache_write = 0
        for i, (posting, digest) in enumerate(todo):
            spent = cost_usd(tokens_in, tokens_out, cache_read, cache_write)
            if not fits_budget(spent, estimated_cost_each(), budget):
                postponed = len(todo) - i
                print(f"  budget reached (${spent:.2f} of ${budget:.2f}): {postponed} postponed")
                break
            row = stored.get(posting.id)
            if row is None:
                row = PostingRequirements(posting_id=posting.id, attempts=0)
                session.add(row)
            try:
                result = extract_requirements(client, posting)
            except ExtractionError as e:
                row.attempts += 1
                row.last_error = str(e)
                failed += 1
                # A rejected answer is still billed.
                tokens_in += e.input_tokens
                tokens_out += e.output_tokens
                cache_read += e.cache_read_tokens
                cache_write += e.cache_write_tokens
                print(f"  FAILED {posting.id} {posting.company}: {e}")
                session.commit()
                continue
            row.requirements = result.requirements.model_dump(mode="json")
            row.content_hash = digest
            row.model = MODEL
            row.input_tokens = result.input_tokens
            row.output_tokens = result.output_tokens
            row.cache_read_tokens = result.cache_read_tokens
            row.cache_write_tokens = result.cache_write_tokens
            row.extracted_at = dt.datetime.now(dt.UTC)
            row.attempts = 0
            row.last_error = None
            session.commit()  # one posting at a time: progress survives a later failure
            done += 1
            tokens_in += result.input_tokens
            tokens_out += result.output_tokens
            cache_read += result.cache_read_tokens
            cache_write += result.cache_write_tokens
            print(f"  ok {posting.id} {posting.company}: {posting.title[:50]}")

        cost = cost_usd(tokens_in, tokens_out, cache_read, cache_write)
        print(
            f"done: {done} extracted, {failed} failed; tokens: {tokens_in:,} input, "
            f"{cache_read:,} cache read, {cache_write:,} cache write, {tokens_out:,} output "
            f"= ${cost:.2f}"
        )
        return StepReport(
            done=done,
            failed=failed,
            postponed=postponed,
            cost=cost,
            detail=f"{done} extracted, {failed} failed"
            + (f", {postponed} postponed" if postponed else ""),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract requirements for open postings.")
    parser.add_argument("--limit", type=int, help="extract at most this many postings")
    parser.add_argument("--dry-run", action="store_true", help="show what would run, no API calls")
    parser.add_argument(
        "--all",
        dest="force",
        action="store_true",
        help="re-extract every open posting, even unchanged ones (e.g. after a prompt change)",
    )
    args = parser.parse_args()
    # Print each line as it happens, even when output goes to a log file.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    run(limit=args.limit, dry_run=args.dry_run, force=args.force)
