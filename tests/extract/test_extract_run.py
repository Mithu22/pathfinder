from pathfinder.extract.run import (
    MAX_ATTEMPTS,
    content_hash,
    cost_usd,
    needs_extraction,
)
from pathfinder.models import Posting, PostingRequirements


def a_posting(description: str = "Build APIs.") -> Posting:
    return Posting(
        id=1, title="Backend Engineer", company="acme", location="SF", description=description
    )


def stored(posting: Posting, attempts: int = 0, ok: bool = True) -> PostingRequirements:
    return PostingRequirements(
        posting_id=posting.id,
        requirements={"required_skills": []} if ok else None,
        content_hash=content_hash(posting) if ok else None,
        attempts=attempts,
    )


def test_content_hash_changes_with_the_text() -> None:
    assert content_hash(a_posting("Build APIs.")) == content_hash(a_posting("Build APIs."))
    assert content_hash(a_posting("Build APIs.")) != content_hash(a_posting("Build APIs in Go."))


def test_new_posting_needs_extraction() -> None:
    posting = a_posting()
    assert needs_extraction(None, content_hash(posting), force=False)


def test_unchanged_posting_is_skipped() -> None:
    posting = a_posting()
    assert not needs_extraction(stored(posting), content_hash(posting), force=False)


def test_changed_posting_is_re_extracted() -> None:
    old = a_posting("Build APIs.")
    assert needs_extraction(stored(old), content_hash(a_posting("Build APIs in Go.")), force=False)


def test_failures_are_retried_up_to_the_limit() -> None:
    posting = a_posting()
    digest = content_hash(posting)
    assert needs_extraction(
        stored(posting, attempts=MAX_ATTEMPTS - 1, ok=False), digest, force=False
    )
    assert not needs_extraction(
        stored(posting, attempts=MAX_ATTEMPTS, ok=False), digest, force=False
    )


def test_force_re_extracts_everything() -> None:
    posting = a_posting()
    assert needs_extraction(stored(posting), content_hash(posting), force=True)


def test_cost_uses_per_million_prices() -> None:
    assert cost_usd(1_000_000, 0, model="claude-opus-5") == 5.00
    assert cost_usd(0, 1_000_000, model="claude-opus-5") == 25.00


def test_cache_reads_and_writes_are_priced() -> None:
    assert cost_usd(0, 0, cache_read_tokens=1_000_000, model="claude-opus-5") == 0.5
    assert cost_usd(0, 0, cache_write_tokens=1_000_000, model="claude-opus-5") == 6.25
