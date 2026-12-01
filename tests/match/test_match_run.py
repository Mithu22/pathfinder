from pathfinder.match.embed import MODEL
from pathfinder.match.run import needs_embedding, text_hash
from pathfinder.models import PostingEmbedding


def stored(text: str = "Backend Engineer.", model: str = MODEL) -> PostingEmbedding:
    return PostingEmbedding(posting_id=1, content_hash=text_hash(text), model=model)


def test_new_posting_needs_embedding() -> None:
    assert needs_embedding(None, text_hash("Backend Engineer."), force=False)


def test_unchanged_posting_is_skipped() -> None:
    assert not needs_embedding(stored(), text_hash("Backend Engineer."), force=False)


def test_changed_summary_is_re_embedded() -> None:
    assert needs_embedding(stored(), text_hash("Backend Engineer. Skills: Go."), force=False)


def test_vector_from_another_model_is_re_embedded() -> None:
    assert needs_embedding(stored(model="old-model"), text_hash("Backend Engineer."), force=False)


def test_force_re_embeds_everything() -> None:
    assert needs_embedding(stored(), text_hash("Backend Engineer."), force=True)
