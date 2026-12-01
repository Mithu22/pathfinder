"""baseline: postings table and pgvector extension

The schema as it existed before Alembic, when `init_db.py` built it with
`Base.metadata.create_all`. A database created that way is already at this
revision: mark it with `alembic stamp 0001` rather than upgrading, or the
CREATE TABLE below fails on the existing table.

Revision ID: 0001
Revises:
Create Date: 2026-09-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Needed from Week 2 on for embedding columns; was created by hand on Day 0.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "postings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("company", sa.String(100), nullable=False),
        sa.Column("external_id", sa.String(100), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("location", sa.Text()),
        sa.Column("remote_policy", sa.Text()),
        sa.Column("description", sa.Text()),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column("raw_json", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "source", "company", "external_id", name="uq_postings_source_company_external_id"
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("postings")
    op.execute("DROP EXTENSION IF EXISTS vector")
