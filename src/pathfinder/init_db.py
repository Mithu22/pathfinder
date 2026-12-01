from pathlib import Path

from alembic import command
from alembic.config import Config

# Repo root, where alembic.ini lives (src/pathfinder/init_db.py -> ../../).
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def main() -> None:
    # Migrations are the only thing that changes the schema; this used to be
    # Base.metadata.create_all, which can create tables but never alter them.
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
