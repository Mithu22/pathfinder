"""Text -> vector, with a small local model: no API key, runs on the CPU.

BAAI/bge-small-en-v1.5 turns a text into 384 numbers and reads up to 512 tokens (longer
text is cut off). Texts with similar meaning get vectors pointing in similar directions.
Changing the model means re-embedding everything, so the model name is stored with each vector.
"""

from functools import cache

import numpy as np
from fastembed import TextEmbedding

MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384


@cache
def _model() -> TextEmbedding:
    # Downloads the model on first use, then loads it from the local cache.
    return TextEmbedding(MODEL)


def embed_passages(texts: list[str]) -> list[np.ndarray]:
    """Vectors for the documents being searched (postings)."""
    return list(_model().passage_embed(texts))


def embed_query(text: str) -> np.ndarray:
    """Vector for what we search with (the profile). bge adds a short search prefix here."""
    return next(iter(_model().query_embed(text)))


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """1.0 = same direction (same meaning). With bge, even unrelated texts score ~0.4-0.5,
    so compare scores with each other rather than reading one on its own."""
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
