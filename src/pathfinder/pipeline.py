"""pathfinder-run: the daily pipeline, in a fixed order, with one shared budget.

ingest -> extract -> embed -> match-skills -> score. Each step already skips work that is
done (content hashes), so a daily run only pays for what is new. A step that fails is
reported and the run carries on with what is stored; tomorrow's run picks up whatever it
left undone. Problems that won't fix themselves are listed under "needs attention".
The output is also saved to data/runs/run_<date>_<time>.log.
"""

import argparse
import datetime as dt
import io
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from sqlalchemy import func, select

from pathfinder.db import get_session
from pathfinder.extract import run as extract_step
from pathfinder.ingest import run as ingest_step
from pathfinder.ingest.targets import TARGETS
from pathfinder.match import run as embed_step
from pathfinder.match import score_run as score_step
from pathfinder.match import skills_run as skills_step
from pathfinder.models import Posting, PostingRequirements, PostingSkillMatch
from pathfinder.report import StepReport

RUNS_DIR = Path("data/runs")
DEFAULT_BUDGET = 2.00
STALE_AFTER = dt.timedelta(days=2)  # a company not fetched successfully for this long


@dataclass
class StepOutcome:
    name: str
    report: StepReport | None  # None when the step failed
    error: str | None = None
    seconds: float = 0.0

    @property
    def status(self) -> str:
        if self.error is not None:
            return "FAILED"
        assert self.report is not None
        return "PARTIAL" if self.report.postponed else "ok"


def run_ingest(dry_run: bool, budget: float | None) -> StepReport:
    if dry_run:
        return StepReport(detail=f"would fetch {len(TARGETS)} companies (free)")
    t = ingest_step.run()
    return StepReport(
        done=t["inserted"] + t["updated"],
        failed=t["fetch_failed"],
        detail=(
            f"{len(TARGETS)} companies · {t['inserted']} new, {t['updated']} changed, "
            f"{t['closed']} closed, {t['reopened']} reopened, {t['fetch_failed']} failed to fetch"
        ),
    )


def run_extract(dry_run: bool, budget: float | None) -> StepReport:
    return extract_step.run(limit=None, dry_run=dry_run, force=False, budget=budget)


def run_embed(dry_run: bool, budget: float | None) -> StepReport:
    return embed_step.run(dry_run=dry_run, force=False)


def run_match_skills(dry_run: bool, budget: float | None) -> StepReport:
    return skills_step.run(limit=None, dry_run=dry_run, force=False, budget=budget)


def make_score(top: int, with_reasons: bool) -> Callable[[bool, float | None], StepReport]:
    def run_score(dry_run: bool, budget: float | None) -> StepReport:
        if dry_run:
            est = score_step.estimated_reasons_cost(top) if with_reasons else 0.0
            extra = f", reasons ~${est:.2f}" if with_reasons else ""
            return StepReport(cost=est, detail=f"would rank and show the top {top}{extra}")
        return score_step.run(top=top, with_reasons=with_reasons, budget=budget)

    return run_score


def run_steps(
    steps: list[tuple[str, Callable[[bool, float | None], StepReport]]],
    dry_run: bool,
    budget: float | None,
) -> list[StepOutcome]:
    """Run each step in order with what's left of the budget; a failure doesn't stop the run."""
    outcomes: list[StepOutcome] = []
    spent = 0.0
    for name, step in steps:
        print(f"\n── {name} " + "─" * (60 - len(name)))
        start = time.monotonic()
        remaining = None if budget is None else max(0.0, budget - spent)
        try:
            report = step(dry_run, remaining)
        except Exception as e:  # noqa: BLE001 - any failure is reported, then the run goes on
            traceback.print_exc(file=sys.stdout)
            outcomes.append(StepOutcome(name, None, f"{type(e).__name__}: {e}"[:200]))
        else:
            spent += report.cost
            outcomes.append(StepOutcome(name, report))
        outcomes[-1].seconds = time.monotonic() - start
    return outcomes


def needs_attention(outcomes: list[StepOutcome], now: dt.datetime) -> list[str]:
    """Problems that won't fix themselves, from today's steps and what's stored."""
    items = [f"{o.name} failed: {o.error}" for o in outcomes if o.error]
    items += [
        f"{o.name}: {o.report.postponed} postponed by the budget (rerun with a higher --budget)"
        for o in outcomes
        if o.report and o.report.postponed and o.status == "PARTIAL"
    ]
    with get_session() as session:
        for table, step in ((PostingRequirements, "extract"), (PostingSkillMatch, "match-skills")):
            gave_up = session.scalars(
                select(table.posting_id)
                .join(Posting, Posting.id == table.posting_id)
                .where(Posting.closed_at.is_(None), table.attempts >= extract_step.MAX_ATTEMPTS)
                .order_by(table.posting_id)
            ).all()
            if gave_up:
                ids = ", ".join(map(str, gave_up[:10])) + (" …" if len(gave_up) > 10 else "")
                items.append(
                    f"{step}: {len(gave_up)} postings gave up after "
                    f"{extract_step.MAX_ATTEMPTS} attempts (ids {ids}); see last_error"
                )
        last_seen = session.execute(
            select(Posting.source, Posting.company, func.max(Posting.last_seen_at))
            .where(Posting.closed_at.is_(None))
            .group_by(Posting.source, Posting.company)
        ).all()
    items += stale_companies(
        [(f"{source}/{company}", seen) for source, company, seen in last_seen], now
    )
    return items


def stale_companies(last_seen: list[tuple[str, dt.datetime | None]], now: dt.datetime) -> list[str]:
    """One line per group of companies with the same number of days since a good fetch."""
    by_days: dict[int, list[str]] = {}
    for name, seen in last_seen:
        if seen is not None and now - seen > STALE_AFTER:
            by_days.setdefault((now - seen).days, []).append(name)
    lines = []
    for days, names in sorted(by_days.items(), reverse=True):
        if len(names) == len(last_seen):
            lines.append(f"ingest: all {len(names)} companies not fetched for {days} days")
        else:
            lines.append(f"ingest: {', '.join(sorted(names))} not fetched for {days} days")
    return lines


def summary_lines(
    outcomes: list[StepOutcome], started: dt.datetime, budget: float | None, dry_run: bool
) -> list[str]:
    total_seconds = sum(o.seconds for o in outcomes)
    cost = sum(o.report.cost for o in outcomes if o.report)
    kind = "dry run" if dry_run else "run"
    minutes, seconds = divmod(int(total_seconds), 60)
    lines = [f"pathfinder {kind} · {started:%Y-%m-%d %H:%M} · {minutes}m {seconds}s"]
    for o in outcomes:
        text = o.error if o.error else o.report.detail if o.report else ""
        price = f" · ${o.report.cost:.2f}" if o.report and o.report.cost else ""
        lines.append(f"  {o.name:13} {o.status:8} {text}{price}")
    label = "estimated cost" if dry_run else "total cost"
    limit = f" (budget ${budget:.2f})" if budget is not None else " (no budget)"
    lines.append(f"  {label:13}          ${cost:.2f}{limit}")
    return lines


class _Tee(io.TextIOBase):
    """Writes everything to the terminal and to the run's log file."""

    def __init__(self, *streams: TextIO) -> None:
        self.streams = streams

    def write(self, text: str) -> int:
        for stream in self.streams:
            stream.write(text)
            stream.flush()
        return len(text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the daily Pathfinder pipeline.")
    parser.add_argument(
        "--budget",
        type=float,
        default=DEFAULT_BUDGET,
        help=f"most this run may spend on Claude, in dollars (default {DEFAULT_BUDGET:.2f})",
    )
    parser.add_argument(
        "--no-budget", action="store_true", help="no spending limit for this run (e.g. a catch-up)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="show what would run; no API calls, no writes"
    )
    parser.add_argument(
        "--top", type=int, default=20, help="how many postings to show (default 20)"
    )
    parser.add_argument(
        "--no-reasons", action="store_true", help="skip Claude's reasons for the top postings"
    )
    args = parser.parse_args()

    budget = None if args.no_budget else args.budget
    started = dt.datetime.now(dt.UTC)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    suffix = "_dry" if args.dry_run else ""
    log_path = RUNS_DIR / f"run_{started.astimezone():%Y-%m-%d_%H%M}{suffix}.log"
    terminal = sys.stdout
    with log_path.open("w", encoding="utf-8") as log:
        sys.stdout = _Tee(terminal, log)
        try:
            steps = [
                ("ingest", run_ingest),
                ("extract", run_extract),
                ("embed", run_embed),
                ("match-skills", run_match_skills),
                ("score", make_score(args.top, not args.no_reasons)),
            ]
            outcomes = run_steps(steps, args.dry_run, budget)
            print("\n" + "═" * 64)
            print("\n".join(summary_lines(outcomes, started.astimezone(), budget, args.dry_run)))
            attention = needs_attention(outcomes, dt.datetime.now(dt.UTC))
            if attention:
                print("needs attention:")
                for item in attention:
                    print(f"  • {item}")
            if args.dry_run:
                estimate = sum(o.report.cost for o in outcomes if o.report)
                if budget is not None and estimate > budget:
                    print(
                        f"over budget: ~${estimate:.2f} estimated vs ${budget:.2f}; a real "
                        "run would postpone some paid work (raise --budget to do it all)"
                    )
                print(
                    "dry run: counts are from what's stored now; later steps will have more to "
                    "do once earlier ones run."
                )
            print(f"log: {log_path}")
        finally:
            sys.stdout = terminal
    if any(o.error for o in outcomes):
        sys.exit(1)
