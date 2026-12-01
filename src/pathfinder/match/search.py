"""Rank open postings by how close their summary is in meaning to the profile."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from pathfinder.match.embed import MODEL, embed_query
from pathfinder.match.summary import profile_summary
from pathfinder.models import Posting, PostingEmbedding
from pathfinder.profile import Profile


def search_similar(session: Session, profile: Profile, k: int = 20) -> list[tuple[Posting, float]]:
    """The k open postings most similar to the profile, with cosine similarity (higher = closer)."""
    query = embed_query(profile_summary(profile))
    # pgvector's <=> operator: cosine distance = 1 - cosine similarity.
    distance = PostingEmbedding.embedding.cosine_distance(query)
    rows = session.execute(
        select(Posting, distance)
        .join(PostingEmbedding, PostingEmbedding.posting_id == Posting.id)
        # Only compare with vectors from the same model as the query.
        .where(Posting.closed_at.is_(None), PostingEmbedding.model == MODEL)
        .order_by(distance)
        .limit(k)
    ).all()
    return [(posting, 1 - dist) for posting, dist in rows]
