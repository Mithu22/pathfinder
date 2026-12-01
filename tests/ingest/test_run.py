from pathfinder.ingest.run import should_sweep


def test_should_sweep_when_fetch_returned_postings() -> None:
    assert should_sweep(fetched=58, open_count=0) is True


def test_should_not_sweep_empty_fetch_when_company_has_open_postings() -> None:
    # An empty board for a company we have 89 open postings for is a broken
    # fetch, not 89 jobs closing at once.
    assert should_sweep(fetched=0, open_count=89) is False


def test_should_sweep_empty_fetch_when_nothing_is_open() -> None:
    # Nothing to wrongly close, so the sweep is harmless.
    assert should_sweep(fetched=0, open_count=0) is True
