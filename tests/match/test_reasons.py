import json
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest
from anthropic.types import TextBlock

from pathfinder.match.reasons import ReasonsError, posting_facts, write_reasons
from pathfinder.match.score import FitScore
from pathfinder.match.skills import NiceMatch, RequiredMatch, SkillMatches
from pathfinder.models import Posting
from pathfinder.profile import Profile

PROFILE = Profile.model_validate(
    {
        "candidate": {"name": "Test", "years_experience": 6.5},
        "location": {"work_modes": ["remote"], "remote_regions": ["US"]},
        "skills": {"strong": ["Azure"], "learning": ["LLM APIs"], "past": ["Typescript"]},
    }
)


def a_fit(**changes: Any) -> FitScore:
    base: dict[str, Any] = {
        "total": 86.2,
        "skills": 0.63,
        "role": 1.0,
        "similarity": 0.96,
        "experience": 1.0,
        "bonus": 0,
        "avoided": False,
        "role_match": "backend engineering",
        "missing": ["Go"],
    }
    return FitScore(**{**base, **changes})


MATCHES = SkillMatches(
    required=[
        RequiredMatch(
            group=["TypeScript"], matched_skill="Typescript", match_type="direct", why="."
        ),
        RequiredMatch(group=["AI SDK"], matched_skill="LLM APIs", match_type="related", why="."),
        RequiredMatch(group=["Go"], matched_skill=None, match_type=None, why="."),
    ],
    nice_to_have=[NiceMatch(skill="AWS", matched_skill="Azure", match_type="related", why=".")],
)


def test_facts_give_levels_tiers_and_gaps() -> None:
    posting = Posting(id=89, company="vercel", title="Software Engineer, AI Gateway")
    assert posting_facts(posting, a_fit(), MATCHES, 5, PROFILE) == (
        "[89] vercel: Software Engineer, AI Gateway\n"
        "Role: backend engineering (a preferred kind of role for the candidate)\n"
        "Required skills met: TypeScript (via Typescript: past); "
        "AI SDK (via LLM APIs: related, learning)\n"
        "Required skills missing: Go\n"
        "Nice-to-haves met: AWS (via Azure: related, strong)\n"
        "Experience asked: 5+ years (candidate's comfortable range: 4-7 years)"
    )


def test_facts_mark_other_and_avoided_roles() -> None:
    posting = Posting(id=1, company="acme", title="Engineer")
    facts = posting_facts(
        posting, a_fit(role=0.0, role_match=None, avoided=True), MATCHES, None, PROFILE
    )
    assert "Role: not one of the candidate's preferred kinds of role; also an avoided" in facts
    assert "Experience asked: not stated" in facts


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


def fake_response(body: Any, stop_reason: str = "end_turn") -> Any:
    content = [TextBlock(type="text", text=json.dumps(body))]
    usage = SimpleNamespace(input_tokens=3000, output_tokens=900)
    return SimpleNamespace(stop_reason=stop_reason, content=content, usage=usage)


def reason(pid: int) -> dict[str, Any]:
    return {"posting_id": pid, "fits": ["Backend role."], "watch": []}


def call(body: Any, stop_reason: str = "end_turn") -> Any:
    fake = FakeClient(fake_response(body, stop_reason))
    return write_reasons(cast(anthropic.Anthropic, fake), {1: "facts 1", 2: "facts 2"}), fake


def test_one_call_for_all_postings_and_reasons_by_id() -> None:
    (by_id, tokens_in, tokens_out), fake = call({"postings": [reason(2), reason(1)]})
    assert set(by_id) == {1, 2} and (tokens_in, tokens_out) == (3000, 900)
    assert len(fake.messages.calls) == 1
    assert fake.messages.calls[0]["messages"][0]["content"] == "facts 1\n\nfacts 2"


@pytest.mark.parametrize(
    "postings",
    [[reason(1)], [reason(1), reason(3)], [reason(1), reason(2), reason(2)]],
)
def test_reasons_must_cover_exactly_the_postings_sent(postings: list[dict[str, Any]]) -> None:
    with pytest.raises(ReasonsError, match="don't match"):
        call({"postings": postings})


def test_early_stop_and_bad_json_are_errors() -> None:
    with pytest.raises(ReasonsError, match="stopped early"):
        call({"postings": [reason(1), reason(2)]}, stop_reason="max_tokens")
    with pytest.raises(ReasonsError, match="failed validation"):
        call({"postings": "nope"})
