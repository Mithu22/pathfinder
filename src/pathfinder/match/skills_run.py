"""pathfinder-match-skills: ask Claude for the skill matches of every posting that passes
the hard filters, and store them.

A posting is (re-)judged when it has no stored result, its request changed (profile
skills, posting skills or instructions), or it was judged by another model. Failures
are recorded and retried on later runs, up to MAX_ATTEMPTS. Commits per posting, since
each call costs money.
"""

import argparse
import datetime as dt
import io
import sys

import anthropic
from sqlalchemy import select

from pathfinder.config import get_settings
from pathfinder.db import get_session
from pathfinder.extract.requirements import JobRequirements
from pathfinder.extract.run import cost_usd
from pathfinder.match.filters import hard_filters
from pathfinder.match.skills import (
    MODEL,
    SkillMatchError,
    build_request,
    judge_skills,
    request_hash,
)
from pathfinder.models import Posting, PostingRequirements, PostingSkillMatch
from pathfinder.profile import load_profile
from pathfinder.report import StepReport, fits_budget

MAX_ATTEMPTS = 3
# Tokens per posting for --dry-run, measured on the 2026-11-20 run of 231 calls. Input is
# mostly fixed: the instructions and the output schema (~1,000 tokens) are sent every time.
ESTIMATED_INPUT = 1_650
ESTIMATED_OUTPUT = 540


def needs_judging(existing: PostingSkillMatch | None, current_hash: str, force: bool) -> bool:
    if force or existing is None:
        return True
    if (
        existing.result is not None
        and existing.input_hash == current_hash
        and existing.model == MODEL
    ):
        return False  # stored answer is for this exact request
    return existing.attempts < MAX_ATTEMPTS


def estimated_cost_each() -> float:
    return cost_usd(ESTIMATED_INPUT, ESTIMATED_OUTPUT, model=MODEL)


def run(limit: int | None, dry_run: bool, force: bool, budget: float | None = None) -> StepReport:
    """budget: stop before a call that would take this run's spending above it (dollars)."""
    profile = load_profile()
    with get_session() as session:
        rows = session.execute(
            select(Posting, PostingRequirements)
            .join(PostingRequirements)
            .where(Posting.closed_at.is_(None), PostingRequirements.requirements.is_not(None))
            .order_by(Posting.id)
        ).all()
        stored = {m.posting_id: m for m in session.scalars(select(PostingSkillMatch))}
        passing = 0
        todo = []
        for posting, extraction in rows:
            req = JobRequirements.model_validate(extraction.requirements)
            if not hard_filters(posting.title, req, profile).passed:
                continue
            passing += 1
            digest = request_hash(build_request(profile, req))
            if needs_judging(stored.get(posting.id), digest, force):
                todo.append((posting, req, digest))
        print(
            f"{len(rows)} open postings with an extraction · {passing} pass the hard filters · "
            f"{len(todo)} need a skill match"
        )
        if limit is not None:
            todo = todo[:limit]
        if dry_run:
            est = estimated_cost_each() * len(todo)
            print(f"dry run: would judge {len(todo)}, estimated ~${est:.2f} with {MODEL}")
            return StepReport(cost=est, detail=f"would judge {len(todo)}")

        client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key)
        done = failed = postponed = tokens_in = tokens_out = 0
        for i, (posting, req, digest) in enumerate(todo):
            spent = cost_usd(tokens_in, tokens_out, model=MODEL)
            if not fits_budget(spent, estimated_cost_each(), budget):
                postponed = len(todo) - i
                print(f"  budget reached (${spent:.2f} of ${budget:.2f}): {postponed} postponed")
                break
            row = stored.get(posting.id)
            if row is None:
                row = PostingSkillMatch(posting_id=posting.id, attempts=0)
                session.add(row)
            try:
                judgment = judge_skills(client, profile, req)
            except SkillMatchError as e:
                row.attempts += 1
                row.last_error = str(e)
                failed += 1
                # A rejected answer is still billed.
                tokens_in += e.input_tokens
                tokens_out += e.output_tokens
                print(f"  FAILED {posting.id} {posting.company}: {e}")
                session.commit()
                continue
            row.result = judgment.matches.model_dump(mode="json")
            row.input_hash = digest
            row.model = MODEL
            row.input_tokens = judgment.input_tokens
            row.output_tokens = judgment.output_tokens
            row.judged_at = dt.datetime.now(dt.UTC)
            row.attempts = 0
            row.last_error = None
            session.commit()  # one posting at a time: paid results survive a later failure
            done += 1
            tokens_in += judgment.input_tokens
            tokens_out += judgment.output_tokens
            print(f"  ok {posting.id} {posting.company}: {posting.title[:50]}")

        cost = cost_usd(tokens_in, tokens_out, model=MODEL)
        print(
            f"done: {done} judged, {failed} failed; tokens: {tokens_in:,} input, "
            f"{tokens_out:,} output = ${cost:.2f}"
        )
        return StepReport(
            done=done,
            failed=failed,
            postponed=postponed,
            cost=cost,
            detail=f"{done} judged, {failed} failed"
            + (f", {postponed} postponed" if postponed else ""),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Judge skill matches for filtered postings.")
    parser.add_argument("--limit", type=int, help="judge at most this many postings")
    parser.add_argument("--dry-run", action="store_true", help="show what would run, no API calls")
    parser.add_argument(
        "--all",
        dest="force",
        action="store_true",
        help="re-judge every passing posting, even unchanged ones",
    )
    args = parser.parse_args()
    # Print each line as it happens, even when output goes to a log file.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    run(limit=args.limit, dry_run=args.dry_run, force=args.force)
