"""posting_requirements: cache_read_tokens, cache_write_tokens

With prompt caching, the API reports cached input separately from input_tokens
(which then counts only the uncached part). Both are needed to price a call.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-05

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "posting_requirements", sa.Column("cache_read_tokens", sa.Integer(), nullable=True)
    )
    op.add_column(
        "posting_requirements", sa.Column("cache_write_tokens", sa.Integer(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("posting_requirements", "cache_write_tokens")
    op.drop_column("posting_requirements", "cache_read_tokens")
