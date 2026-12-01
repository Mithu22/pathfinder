"""What one pipeline step reports back, and the run-wide spending check."""

from dataclasses import dataclass


@dataclass
class StepReport:
    done: int = 0  # items processed successfully
    failed: int = 0  # items that failed (recorded, retried on a later run)
    postponed: int = 0  # items left for a later run because the budget ran out
    cost: float = 0.0  # US dollars, including calls whose answers were rejected
    detail: str = ""  # one line of step-specific counts for the summary


def fits_budget(spent: float, next_estimate: float, budget: float | None) -> bool:
    """True if one more call, estimated at next_estimate dollars, stays within budget."""
    return budget is None or spent + next_estimate <= budget
