"""pathfinder-embed: store a vector for every open posting that has an extraction.

A posting is (re-)embedded when it has no vector yet, its summary text changed (e.g. it
was re-extracted), or its vector came from a different model. Local and free, so there's
no cost estimate or retry tracking: if the model fails, the run stops.
"""

import argparse
import datetime as dt
import hashlib
import io
import sys

from sqlalchemy import select

from pathfinder.db import get_session
from pathfinder.extract.requirements import JobRequirements
from pathfinder.match.embed import MODEL, embed_passages
from pathfinder.match.summary import requirements_summary
from pathfinder.models import Posting, PostingEmbedding, PostingRequirements
from pathfinder.report import StepReport


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def needs_embedding(existing: PostingEmbedding | None, current_hash: str, force: bool) -> bool:
    if force or existing is None:
        return True
    return existing.content_hash != current_hash or existing.model != MODEL


def run(dry_run: bool, force: bool) -> StepReport:
    with get_session() as session:
        rows = session.execute(
            select(Posting, PostingRequirements)
            .join(PostingRequirements)
            .where(Posting.closed_at.is_(None), PostingRequirements.requirements.is_not(None))
            .order_by(Posting.id)
        ).all()
        stored = {e.posting_id: e for e in session.scalars(select(PostingEmbedding))}
        todo = []
        for posting, extraction in rows:
            req = JobRequirements.model_validate(extraction.requirements)
            text = requirements_summary(posting.title, req)
            digest = text_hash(text)
            if needs_embedding(stored.get(posting.id), digest, force):
                todo.append((posting.id, text, digest))
        print(f"{len(rows)} open postings with an extraction · {len(todo)} need embedding")
        if dry_run or not todo:
            verb = "would embed" if dry_run else "embedded"
            return StepReport(
                detail=f"{verb} {len(todo) if dry_run else 0}",
            )

        # One call for all texts: fastembed batches them internally.
        vectors = embed_passages([text for _, text, _ in todo])
        now = dt.datetime.now(dt.UTC)
        for (posting_id, _, digest), vector in zip(todo, vectors, strict=True):
            row = stored.get(posting_id)
            if row is None:
                row = PostingEmbedding(posting_id=posting_id)
                session.add(row)
            row.embedding = vector
            row.model = MODEL
            row.content_hash = digest
            row.embedded_at = now
        session.commit()
        print(f"done: {len(todo)} embedded with {MODEL}")
        return StepReport(done=len(todo), detail=f"{len(todo)} embedded")


def main() -> None:
    parser = argparse.ArgumentParser(description="Embed open postings' requirement summaries.")
    parser.add_argument("--dry-run", action="store_true", help="show what would run, embed nothing")
    parser.add_argument(
        "--all",
        dest="force",
        action="store_true",
        help="re-embed every posting, even unchanged ones",
    )
    args = parser.parse_args()
    # Print each line as it happens, even when output goes to a log file.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    run(dry_run=args.dry_run, force=args.force)
