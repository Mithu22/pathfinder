"""posting lifecycle: last_seen_at, closed_at; rename fetched_at to updated_at

Ingest only touches postings the ATS returns, so postings taken off a board
stayed "open" forever. `last_seen_at` / `closed_at` let ingest mark them closed.

`fetched_at` only ever moved when a posting's content changed, so it is renamed
to `updated_at` to stop it reading as "last fetched" next to `last_seen_at`.

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("postings", "fetched_at", new_column_name="updated_at")
    # Existing rows get the migration time; the next ingest run corrects them.
    op.add_column(
        "postings",
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.add_column("postings", sa.Column("closed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("postings", "closed_at")
    op.drop_column("postings", "last_seen_at")
    op.alter_column("postings", "updated_at", new_column_name="fetched_at")
