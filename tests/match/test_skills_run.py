from pathfinder.match.skills import MODEL
from pathfinder.match.skills_run import MAX_ATTEMPTS, needs_judging
from pathfinder.models import PostingSkillMatch


def stored(ok: bool = True, attempts: int = 0, model: str = MODEL) -> PostingSkillMatch:
    return PostingSkillMatch(
        posting_id=1,
        result={"required": [], "nice_to_have": []} if ok else None,
        input_hash="abc" if ok else None,
        model=model,
        attempts=attempts,
    )


def test_new_posting_is_judged() -> None:
    assert needs_judging(None, "abc", force=False)


def test_unchanged_request_is_skipped() -> None:
    assert not needs_judging(stored(), "abc", force=False)


def test_changed_request_or_model_is_rejudged() -> None:
    assert needs_judging(stored(), "def", force=False)
    assert needs_judging(stored(model="claude-sonnet-5"), "abc", force=False)


def test_failures_are_retried_up_to_the_limit() -> None:
    assert needs_judging(stored(ok=False, attempts=MAX_ATTEMPTS - 1), "abc", force=False)
    assert not needs_judging(stored(ok=False, attempts=MAX_ATTEMPTS), "abc", force=False)


def test_force_rejudges() -> None:
    assert needs_judging(stored(), "abc", force=True)
