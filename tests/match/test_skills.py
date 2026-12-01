import json
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest
from anthropic.types import TextBlock

from pathfinder.extract.requirements import JobRequirements
from pathfinder.match.skills import (
    SkillMatchError,
    build_request,
    build_user_message,
    judge_skills,
    request_hash,
)
from pathfinder.profile import Profile


def a_profile(learning: list[str] | None = None) -> Profile:
    return Profile.model_validate(
        {
            "candidate": {"name": "Test", "years_experience": 6},
            "location": {"work_modes": ["remote"], "remote_regions": ["US"]},
            "skills": {
                "strong": ["SQL / relational databases", "Azure"],
                "learning": learning if learning is not None else ["Python"],
                "past": ["Java"],
            },
        }
    )


REQ = JobRequirements(required_skills=[["PostgreSQL"], ["Go", "Rust"]], nice_to_have_skills=["AWS"])


def answer(**changes: Any) -> dict[str, Any]:
    """A correct answer for REQ; keyword arguments replace parts of it."""
    good: dict[str, Any] = {
        "required": [
            {
                "group": ["PostgreSQL"],
                "matched_skill": "SQL / relational databases",
                "match_type": "direct",
                "why": "PostgreSQL is a relational database",
            },
            {
                "group": ["Go", "Rust"],
                "matched_skill": None,
                "match_type": None,
                "why": "no Go or Rust",
            },
        ],
        "nice_to_have": [
            {
                "skill": "AWS",
                "matched_skill": "Azure",
                "match_type": "related",
                "why": "comparable cloud platform",
            },
        ],
    }
    return {**good, **changes}


class FakeMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


class FakeClient:
    def __init__(self, response: Any) -> None:
        self.messages = FakeMessages(response)


def fake_response(body: dict[str, Any] | None, stop_reason: str = "end_turn") -> Any:
    content = [] if body is None else [TextBlock(type="text", text=json.dumps(body))]
    usage = SimpleNamespace(input_tokens=700, output_tokens=300)
    return SimpleNamespace(stop_reason=stop_reason, content=content, usage=usage)


def judge(body: dict[str, Any] | None, stop_reason: str = "end_turn") -> Any:
    fake = FakeClient(fake_response(body, stop_reason))
    return judge_skills(cast(anthropic.Anthropic, fake), a_profile(), REQ), fake


def test_user_message_lists_levels_and_numbered_requirements() -> None:
    assert build_user_message(a_profile(), REQ) == (
        "Candidate skills\n"
        "Strong: SQL / relational databases, Azure\n"
        "Learning: Python\n"
        "Past: Java\n"
        "\n"
        "Required (a group is met by any one of its items)\n"
        "1. PostgreSQL\n"
        "2. Go | Rust\n"
        "Nice to have\n"
        "1. AWS"
    )


def test_hash_changes_with_either_side_only() -> None:
    base = request_hash(build_request(a_profile(), REQ))
    assert request_hash(build_request(a_profile(), REQ)) == base
    assert request_hash(build_request(a_profile(learning=["Python", "Go"]), REQ)) != base
    other_req = JobRequirements(required_skills=[["PostgreSQL"]], nice_to_have_skills=["AWS"])
    assert request_hash(build_request(a_profile(), other_req)) != base


def test_good_answer_is_returned_with_tokens() -> None:
    judgment, fake = judge(answer())
    assert judgment.matches.nice_to_have[0].match_type == "related"
    assert (judgment.input_tokens, judgment.output_tokens) == (700, 300)
    assert len(fake.messages.calls) == 1


def test_nothing_to_judge_skips_the_call() -> None:
    fake = FakeClient(fake_response(answer()))
    judgment = judge_skills(cast(anthropic.Anthropic, fake), a_profile(), JobRequirements())
    assert judgment.matches.required == [] and judgment.input_tokens == 0
    assert fake.messages.calls == []


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (answer(required=answer()["required"][:1]), "1 required answers for 2 groups"),
        (answer(nice_to_have=[]), "0 nice-to-have answers"),
        (
            answer(
                required=[{**answer()["required"][0], "group": ["MySQL"]}, answer()["required"][1]]
            ),
            "repeats a different group",
        ),
        (
            answer(nice_to_have=[{**answer()["nice_to_have"][0], "matched_skill": "GCP"}]),
            "not one of the candidate's skills",
        ),
        (
            answer(nice_to_have=[{**answer()["nice_to_have"][0], "match_type": None}]),
            "match_type",
        ),
    ],
)
def test_misaligned_answers_are_rejected(body: dict[str, Any], message: str) -> None:
    with pytest.raises(SkillMatchError, match=message):
        judge(body)


def test_repeated_group_may_differ_in_case_and_spaces() -> None:
    body = answer(
        required=[{**answer()["required"][0], "group": [" postgresql "]}, answer()["required"][1]]
    )
    judgment, _ = judge(body)
    assert judgment.matches.required[0].matched_skill == "SQL / relational databases"


def test_repeated_group_may_come_back_as_one_string() -> None:
    body = answer(
        required=[answer()["required"][0], {**answer()["required"][1], "group": ["Go | Rust"]}]
    )
    judgment, _ = judge(body)
    assert judgment.matches.required[1].matched_skill is None


def test_early_stop_and_bad_json_are_errors() -> None:
    with pytest.raises(SkillMatchError, match="stopped early"):
        judge(answer(), stop_reason="max_tokens")
    with pytest.raises(SkillMatchError, match="no text"):
        judge(None)
    with pytest.raises(SkillMatchError, match="failed validation"):
        judge({"required": "nope"})


def test_rejected_answer_keeps_its_tokens_for_the_cost() -> None:
    with pytest.raises(SkillMatchError) as info:
        judge(answer(nice_to_have=[]))  # fails the alignment check after the call
    assert (info.value.input_tokens, info.value.output_tokens) == (700, 300)
