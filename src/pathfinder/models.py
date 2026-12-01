import datetime as dt
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pathfinder.db import Base


class Posting(Base):
    __tablename__ = "postings"
    __table_args__ = (
        UniqueConstraint(
            "source", "company", "external_id", name="uq_postings_source_company_external_id"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    company: Mapped[str] = mapped_column(String(100))
    external_id: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(Text)
    remote_policy: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    posted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    raw_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Last time the posting's content changed (only bumped when the upsert finds a difference).
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Last ingest run whose fetch returned this posting.
    last_seen_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Set when a successful fetch no longer returns the posting; NULL means still open.
    closed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class PostingRequirements(Base):
    """Claude's extraction for one posting: the latest good result, plus failures since then."""

    __tablename__ = "posting_requirements"

    posting_id: Mapped[int] = mapped_column(
        ForeignKey("postings.id", ondelete="CASCADE"), primary_key=True
    )
    # JobRequirements as JSON; NULL until the first successful extraction.
    requirements: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # sha256 of the text Claude read. When the posting's text changes, it no longer matches.
    content_hash: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(50))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    # Prompt-cache usage; input_tokens above counts only the uncached part.
    cache_read_tokens: Mapped[int | None] = mapped_column(Integer)
    cache_write_tokens: Mapped[int | None] = mapped_column(Integer)
    extracted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    # Failed attempts since the last success, and the latest error; retried up to a limit.
    attempts: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    last_error: Mapped[str | None] = mapped_column(Text)


class PostingEmbedding(Base):
    """A vector for one posting's requirements summary, used to rank postings by meaning."""

    __tablename__ = "posting_embeddings"

    posting_id: Mapped[int] = mapped_column(
        ForeignKey("postings.id", ondelete="CASCADE"), primary_key=True
    )
    # Must equal match.embed.DIMENSIONS; a model with a different size needs a migration.
    embedding: Mapped[Any] = mapped_column(Vector(384))
    # Vectors from different models can't be compared: re-embed when this isn't the current model.
    model: Mapped[str] = mapped_column(String(100))
    # sha256 of the summary text that was embedded; re-embed when the summary changes.
    content_hash: Mapped[str] = mapped_column(String(64))
    embedded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))


class PostingSkillMatch(Base):
    """Claude's judgment of which profile skills meet a posting's skills (facts, not scores)."""

    __tablename__ = "posting_skill_matches"

    posting_id: Mapped[int] = mapped_column(
        ForeignKey("postings.id", ondelete="CASCADE"), primary_key=True
    )
    # SkillMatches as JSON; NULL until the first successful judgment.
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # sha256 of the whole request (instructions, schema, both skill lists): a change re-judges.
    input_hash: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(50))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    judged_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    # Failed attempts since the last success, and the latest error; retried up to a limit.
    attempts: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
