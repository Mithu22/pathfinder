from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest
from anthropic.types import TextBlock
from pydantic import ValidationError

from pathfinder.extract.extractor import (
    OUTPUT_SCHEMA,
    ExtractionError,
    build_request,
    extract_requirements,
    posting_to_text,
)
from pathfinder.extract.requirements import JobRequirements
from pathfinder.models import Posting


def test_full_posting_is_formatted() -> None:
    posting = Posting(
        title="Backend Engineer",
        company="acme",
        location="San Francisco, CA",
        description="Build APIs.",
    )

    text = posting_to_text(posting)

    expected = "Title: Backend Engineer\nCompany: acme\nLocation: San Francisco, CA\n\nBuild APIs."
    assert text == expected


@pytest.mark.parametrize("location", [None, ""])
def test_missing_location_shows_unknown(location: str | None) -> None:
    posting = Posting(
        title="Backend Engineer",
        company="acme",
        location=location,
        description="Build APIs.",
    )

    text = posting_to_text(posting)

    expected = "Title: Backend Engineer\nCompany: acme\nLocation: Unknown\n\nBuild APIs."
    assert text == expected


@pytest.mark.parametrize("description", [None, ""])
def test_missing_description_shows_placeholder(description: str | None) -> None:
    posting = Posting(
        title="Backend Engineer",
        company="acme",
        location="San Francisco, CA",
        description=description,
    )

    text = posting_to_text(posting)

    expected = (
        "Title: Backend Engineer\nCompany: acme\nLocation: San Francisco, CA\n\n"
        "(no description provided)"
    )
    assert text == expected


def test_build_request_has_everything_parse_needs() -> None:
    posting = Posting(
        title="Backend Engineer",
        company="acme",
        location="San Francisco, CA",
        description="Build APIs.",
    )

    request = build_request(posting)

    assert set(request) == {"model", "max_tokens", "system", "messages", "output_config"}

    assert request["model"] == "claude-opus-5"

    assert request["messages"][-1] == {"role": "user", "content": posting_to_text(posting)}

    assert request["output_config"]["format"]["schema"] is OUTPUT_SCHEMA


def test_examples_come_before_the_posting() -> None:
    messages = build_request(a_posting())["messages"]

    # 3 examples (user posting, assistant answer) and then the real posting.
    assert [m["role"] for m in messages] == ["user", "assistant"] * 3 + ["user"]
    for answer in messages[1:6:2]:
        content = answer["content"]
        text = content if isinstance(content, str) else content[0]["text"]
        JobRequirements.model_validate_json(text)


def test_cache_point_is_on_the_last_example_only() -> None:
    messages = build_request(a_posting())["messages"]

    last_example = messages[5]["content"][0]
    assert last_example["cache_control"] == {"type": "ephemeral"}
    assert all(isinstance(m["content"], str) for m in messages[:5])
    assert isinstance(messages[6]["content"], str)  # the posting itself is not cached


def test_output_schema_requires_every_field() -> None:
    # An all-optional schema was rejected as "too complex"; every field must be required.
    assert sorted(OUTPUT_SCHEMA["required"]) == sorted(JobRequirements.model_fields)
    assert OUTPUT_SCHEMA["additionalProperties"] is False


# --- extract_requirements, with a fake client (no API calls) ---


class FakeMessages:
    """Stands in for client.messages: returns a canned response and records each call."""

    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


class FakeClient:
    def __init__(self, response: Any) -> None:
        self.messages = FakeMessages(response)


def fake_response(text: str | None, stop_reason: str = "end_turn") -> Any:
    """A response shaped like the SDK's: a stop_reason and a list of content blocks."""
    content = [] if text is None else [TextBlock(type="text", text=text)]
    usage = SimpleNamespace(
        input_tokens=1000,
        output_tokens=200,
        cache_read_input_tokens=9000,
        cache_creation_input_tokens=None,
    )
    return SimpleNamespace(stop_reason=stop_reason, content=content, usage=usage)


def a_posting(description: str | None = "Build APIs.") -> Posting:
    return Posting(
        id=1,
        title="Backend Engineer",
        company="acme",
        location="San Francisco, CA",
        description=description,
    )


def test_empty_description_skips_the_call() -> None:
    fake = FakeClient(fake_response("{}"))

    result = extract_requirements(cast(anthropic.Anthropic, fake), a_posting(description=""))

    assert result.requirements == JobRequirements()
    assert (result.input_tokens, result.output_tokens) == (0, 0)
    assert fake.messages.calls == []


def test_good_answer_is_returned() -> None:
    answer = JobRequirements(seniority="Senior", work_modes=["remote"]).model_dump_json()
    fake = FakeClient(fake_response(answer))

    result = extract_requirements(cast(anthropic.Anthropic, fake), a_posting())

    assert result.requirements.seniority == "Senior"
    assert result.requirements.work_modes == ["remote"]
    assert (result.input_tokens, result.output_tokens) == (1000, 200)
    assert (result.cache_read_tokens, result.cache_write_tokens) == (9000, 0)
    assert len(fake.messages.calls) == 1


def test_stopping_early_raises() -> None:
    fake = FakeClient(fake_response("{}", stop_reason="max_tokens"))

    with pytest.raises(ExtractionError, match="max_tokens"):
        extract_requirements(cast(anthropic.Anthropic, fake), a_posting())


def test_no_text_block_raises() -> None:
    fake = FakeClient(fake_response(None))

    with pytest.raises(ExtractionError, match="no text"):
        extract_requirements(cast(anthropic.Anthropic, fake), a_posting())


def test_rule_breaking_answer_raises_with_cause() -> None:
    fake = FakeClient(fake_response('{"salary_min": 300000, "salary_max": 200000}'))

    with pytest.raises(ExtractionError, match="failed validation") as exc_info:
        extract_requirements(cast(anthropic.Anthropic, fake), a_posting())

    assert isinstance(exc_info.value.__cause__, ValidationError)


def test_rejected_answer_keeps_its_tokens_for_the_cost() -> None:
    fake = FakeClient(fake_response("{not json"))
    with pytest.raises(ExtractionError) as info:
        extract_requirements(cast(anthropic.Anthropic, fake), a_posting())
    assert (info.value.input_tokens, info.value.output_tokens) == (1000, 200)
    assert info.value.cache_read_tokens == 9000
