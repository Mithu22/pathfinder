"""posting_embeddings: one vector per posting

A 384-number vector (BAAI/bge-small-en-v1.5) of each posting's requirements summary,
with the model that made it and the hash of the text embedded, so a changed summary or
a new model triggers a re-embed. No vector index: at a few hundred rows an exact scan
is instant. A model with a different vector size needs a new migration.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-18

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "posting_embeddings",
        sa.Column("posting_id", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["posting_id"], ["postings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("posting_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("posting_embeddings")
