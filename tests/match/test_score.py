from typing import Any

import pytest

from pathfinder.extract.requirements import JobRequirements
from pathfinder.match.score import (
    experience_score,
    rescale,
    role_score,
    score_fit,
    skill_score,
)
from pathfinder.match.skills import NiceMatch, RequiredMatch, SkillMatches
from pathfinder.profile import Profile

PROFILE = Profile.model_validate(
    {
        "candidate": {"name": "Test", "years_experience": 6.5},
        "location": {"work_modes": ["remote"], "remote_regions": ["US"]},
        "target_roles": {
            "role_categories": {
                "preferred": ["backend engineering"],
                "also_open_to": ["forward deployed engineering"],
                "avoid": ["reliability engineering"],
            }
        },
        "skills": {"strong": ["Azure"], "learning": ["Python"], "past": ["Java"]},
    }
)


def req_match(skill: str | None, kind: Any = "direct", group: str = "X") -> RequiredMatch:
    return RequiredMatch(
        group=[group], matched_skill=skill, match_type=kind if skill else None, why="."
    )


def nice_match(skill: str | None, kind: Any = "direct") -> NiceMatch:
    return NiceMatch(skill="Y", matched_skill=skill, match_type=kind if skill else None, why=".")


def test_skill_score_averages_required_groups_by_level() -> None:
    matches = SkillMatches(
        required=[req_match("Azure"), req_match("Python"), req_match(None)], nice_to_have=[]
    )
    score, bonus, _, missing = skill_score(matches, PROFILE)
    assert score == pytest.approx((1.0 + 0.5 + 0.0) / 3)
    assert bonus == 0 and missing == ["X"]


def test_nice_to_have_bonus_counts_each_skill_once_up_to_five() -> None:
    many = Profile.model_validate(
        {**PROFILE.model_dump(), "skills": {"strong": [f"S{i}" for i in range(7)]}}
    )
    matches = SkillMatches(
        required=[req_match("S0")], nice_to_have=[nice_match(f"S{i}") for i in range(1, 7)]
    )
    assert skill_score(matches, many)[1] == 5  # 6 distinct extra skills, capped at 5


def test_nice_to_have_bonus_ignores_repeats_and_skills_used_for_required() -> None:
    matches = SkillMatches(
        required=[req_match("Azure")],
        nice_to_have=[nice_match("Azure"), nice_match("Java"), nice_match("Java", "related")],
    )
    assert skill_score(matches, PROFILE)[1] == 1  # only Java: Azure already met a requirement


def test_no_required_skills_uses_nice_to_haves_and_no_bonus() -> None:
    matches = SkillMatches(required=[], nice_to_have=[nice_match("Azure"), nice_match(None)])
    score, bonus, _, _ = skill_score(matches, PROFILE)
    assert score == pytest.approx(0.5) and bonus == 0


def test_no_skills_listed_is_neutral() -> None:
    assert skill_score(SkillMatches(required=[], nice_to_have=[]), PROFILE)[0] == 0.5


def test_related_match_is_described() -> None:
    matches = SkillMatches(required=[req_match("Azure", "related", group="AWS")], nice_to_have=[])
    assert skill_score(matches, PROFILE)[2] == ["AWS (related: Azure)"]


@pytest.mark.parametrize(
    ("categories", "expected"),
    [
        (["backend engineering", "forward deployed engineering"], (1.0, False)),
        (["forward deployed engineering"], (0.5, False)),
        (["sales"], (0.0, False)),
        (["platform engineering", "site reliability engineering"], (0.0, True)),
        ([], (0.0, False)),
    ],
)
def test_role_score_takes_the_best_tier_and_flags_avoid(
    categories: list[str], expected: tuple[float, bool]
) -> None:
    value, _, avoided = role_score(JobRequirements(role_categories=categories), PROFILE)
    assert (value, avoided) == expected


@pytest.mark.parametrize(
    ("years", "expected"),
    [(None, 1.0), (2, 0.5), (3, 0.5), (4, 1.0), (7, 1.0), (8, 0.25), (12, 0.25)],
)
def test_experience_score(years: int | None, expected: float) -> None:
    assert experience_score(JobRequirements(min_years_experience=years)) == expected


def test_total_uses_the_weights_and_avoid_penalty() -> None:
    req = JobRequirements(role_categories=["backend engineering", "site reliability engineering"])
    matches = SkillMatches(required=[req_match("Azure")], nice_to_have=[nice_match("Java")])
    fit = score_fit(req, matches, similarity=0.5, profile=PROFILE)
    # skills 30*1 + role 25*1 + similarity 30*0.5 + experience 15*1 + bonus 1 - avoid 15
    assert fit.total == pytest.approx(30 + 25 + 15 + 15 + 1 - 15)
    assert fit.avoided and fit.role_match == "backend engineering"


def test_total_is_capped_at_100() -> None:
    matches = SkillMatches(required=[req_match("Azure")], nice_to_have=[nice_match("Java")] * 5)
    req = JobRequirements(role_categories=["backend engineering"])
    assert score_fit(req, matches, similarity=1.0, profile=PROFILE).total == 100


def test_rescale_spreads_to_zero_one() -> None:
    assert rescale({1: 0.6, 2: 0.7, 3: 0.8}) == pytest.approx({1: 0.0, 2: 0.5, 3: 1.0})
    assert rescale({1: 0.7, 2: 0.7}) == {1: 0.5, 2: 0.5}
    assert rescale({}) == {}
