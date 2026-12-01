from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from pathfinder.config import get_settings


class Base(DeclarativeBase):
    pass


@cache
def _session_factory() -> sessionmaker[Session]:
    # Built on first use, not at import, so code and tests that never touch the database
    # don't need DATABASE_URL (e.g. a fresh clone with no .env yet).
    engine = create_engine(get_settings().database_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def SessionLocal() -> Session:  # keeps the conventional SQLAlchemy name
    return _session_factory()()


@contextmanager
def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
