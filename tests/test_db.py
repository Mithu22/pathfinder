from typing import cast

import pytest

from pathfinder import db


class FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        self.closed = True


def test_get_session_commits_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSession()
    monkeypatch.setattr(db, "SessionLocal", lambda: fake)

    with db.get_session() as session:
        assert cast(object, session) is fake

    assert fake.committed is True
    assert fake.rolled_back is False
    assert fake.closed is True


def test_get_session_rolls_back_and_reraises_on_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSession()
    monkeypatch.setattr(db, "SessionLocal", lambda: fake)

    with pytest.raises(RuntimeError, match="boom"), db.get_session():
        raise RuntimeError("boom")

    assert fake.committed is False
    assert fake.rolled_back is True
    assert fake.closed is True
