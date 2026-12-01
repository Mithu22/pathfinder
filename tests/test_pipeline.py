import datetime as dt

import pytest

from pathfinder.pipeline import StepOutcome, run_steps, stale_companies, summary_lines
from pathfinder.report import StepReport, fits_budget

NOW = dt.datetime(2026, 11, 24, 12, tzinfo=dt.UTC)


def test_fits_budget() -> None:
    assert fits_budget(1.50, 0.40, 2.00)
    assert not fits_budget(1.80, 0.40, 2.00)
    assert fits_budget(100.0, 1.0, None)  # no budget


def test_status_ok_partial_failed() -> None:
    assert StepOutcome("extract", StepReport(done=3)).status == "ok"
    assert StepOutcome("extract", StepReport(done=3, postponed=2)).status == "PARTIAL"
    assert StepOutcome("extract", None, error="APIConnectionError: timed out").status == "FAILED"


def test_a_failed_step_does_not_stop_the_run_and_budget_is_shared() -> None:
    seen_budgets: list[float | None] = []

    def paid(cost: float):  # type: ignore[no-untyped-def]
        def step(dry_run: bool, budget: float | None) -> StepReport:
            seen_budgets.append(budget)
            return StepReport(done=1, cost=cost)

        return step

    def broken(dry_run: bool, budget: float | None) -> StepReport:
        raise RuntimeError("network down")

    outcomes = run_steps(
        [("extract", paid(1.25)), ("embed", broken), ("match-skills", paid(0.5))],
        dry_run=False,
        budget=2.00,
    )
    assert [o.status for o in outcomes] == ["ok", "FAILED", "ok"]
    assert outcomes[1].error == "RuntimeError: network down"
    assert seen_budgets == [2.00, pytest.approx(0.75)]  # what's left after extract


def test_summary_shows_each_step_and_the_total() -> None:
    outcomes = [
        StepOutcome("extract", StepReport(done=15, cost=0.46, detail="15 extracted, 0 failed")),
        StepOutcome("embed", None, error="RuntimeError: boom"),
    ]
    lines = summary_lines(outcomes, NOW, budget=2.0, dry_run=False)
    assert lines[1] == "  extract       ok       15 extracted, 0 failed · $0.46"
    assert lines[2] == "  embed         FAILED   RuntimeError: boom"
    assert lines[3] == "  total cost             $0.46 (budget $2.00)"


def test_stale_companies_are_grouped() -> None:
    old, fresh = NOW - dt.timedelta(days=18), NOW - dt.timedelta(hours=3)
    assert stale_companies([("a", old), ("b", old)], NOW) == [
        "ingest: all 2 companies not fetched for 18 days"
    ]
    assert stale_companies([("a", old), ("b", fresh), ("c", old)], NOW) == [
        "ingest: a, c not fetched for 18 days"
    ]
    assert stale_companies([("a", fresh)], NOW) == []
