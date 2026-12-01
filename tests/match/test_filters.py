from typing import Any

import pytest

from pathfinder.extract.requirements import JobRequirements
from pathfinder.match.filters import hard_filters, location_reason, mentions_any
from pathfinder.profile import Profile


def a_profile(**location: Any) -> Profile:
    return Profile.model_validate(
        {
            "candidate": {"name": "Test", "years_experience": 6, "needs_visa_sponsorship": True},
            "target_roles": {
                "exclude_titles": ["Manager", "SRE"],
                "include_title_keywords": ["engineer"],
            },
            "location": {
                "work_modes": ["hybrid", "remote", "onsite"],
                "office_cities": ["San Francisco", "Berkeley"],
                "remote_regions": ["US", "United States", "Global"],
                **location,
            },
        }
    )


def test_mentions_any_uses_whole_words() -> None:
    assert mentions_any("South San Francisco", ["San Francisco"])
    assert mentions_any("Pacific time zone (United States)", ["United States"])
    assert not mentions_any("Australia", ["US"])


@pytest.mark.parametrize(
    ("posting", "passes"),
    [
        ({"work_modes": ["remote"], "remote_regions": ["US"]}, True),
        ({"work_modes": ["remote"], "remote_regions": ["Canada", "UK"]}, False),
        ({"work_modes": ["remote"]}, True),  # remote, no region named
        ({"work_modes": ["hybrid"], "office_locations": ["San Francisco"]}, True),
        ({"work_modes": ["hybrid"], "office_locations": ["London"]}, False),
        ({"work_modes": ["onsite"]}, True),  # in office, city not named
        # Either option is enough: hybrid in London fails, remote in the US passes.
        (
            {
                "work_modes": ["hybrid", "remote"],
                "office_locations": ["London"],
                "remote_regions": ["United States"],
            },
            True,
        ),
        ({}, True),  # nothing stated at all
        ({"office_locations": ["Berkeley"]}, True),  # no mode, but a city that fits
        ({"office_locations": ["London"]}, False),  # no mode, only other places
    ],
)
def test_location(posting: dict[str, Any], passes: bool) -> None:
    reason = location_reason(JobRequirements.model_validate(posting), a_profile())
    assert (reason is None) is passes


def test_remote_posting_fails_if_remote_is_not_acceptable() -> None:
    profile = a_profile(work_modes=["onsite"], remote_regions=[])
    req = JobRequirements(work_modes=["remote"], remote_regions=["US"])
    assert location_reason(req, profile) is not None


def test_visa_no_excludes_and_unknown_flags() -> None:
    profile = a_profile()

    def sf_office(visa: bool | None) -> JobRequirements:
        return JobRequirements(
            work_modes=["onsite"], office_locations=["San Francisco"], visa_sponsorship=visa
        )

    no = hard_filters("Backend Engineer", sf_office(False), profile)
    unknown = hard_filters("Backend Engineer", sf_office(None), profile)
    yes = hard_filters("Backend Engineer", sf_office(True), profile)
    assert not no.passed and "sponsor" in no.excluded[0]
    assert unknown.passed and unknown.flags == ["sponsorship not mentioned: ask"]
    assert yes.passed and yes.flags == []


def test_title_is_checked_again() -> None:
    result = hard_filters("Staff Engineer - Databases SRE", JobRequirements(), a_profile())
    assert not result.passed and "title" in result.excluded[0]


def test_several_reasons_are_all_reported() -> None:
    req = JobRequirements(visa_sponsorship=False, office_locations=["London"])
    assert len(hard_filters("Engineering Manager", req, a_profile()).excluded) == 3
