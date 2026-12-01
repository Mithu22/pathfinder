from pgvector.sqlalchemy import Vector

from pathfinder.match.embed import DIMENSIONS
from pathfinder.models import PostingEmbedding


def test_vector_column_matches_model_size() -> None:
    # The column is vector(384) in models.py and migration 0005; a model change must update both.
    column_type = PostingEmbedding.__table__.c.embedding.type
    assert isinstance(column_type, Vector)
    assert column_type.dim == DIMENSIONS
