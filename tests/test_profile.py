from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from pathfinder.config import get_settings
from pathfinder.profile import Profile, TargetRoles, load_profile

# The sample shipped in the repo; the real profile.yaml is git-ignored.
SAMPLE_PROFILE = Path(__file__).resolve().parents[1] / "profile.example.yaml"


def _minimal() -> dict[str, Any]:
    return {
        "candidate": {"name": "Test", "years_experience": 3},
        "location": {"work_modes": ["remote"], "remote_regions": ["US"]},
    }


def test_sample_profile_loads() -> None:
    profile = load_profile(SAMPLE_PROFILE)

    assert profile.candidate.name


def test_minimal_profile_fills_defaults() -> None:
    profile = Profile.model_validate(_minimal())

    assert profile.candidate.needs_visa_sponsorship is False
    assert profile.target_roles.titles == []
    assert profile.skills.strong == []
    assert profile.company_preferences.size_preference == ""
    assert profile.location.office_cities == []
    assert profile.location.travel_ok is False
    assert profile.dealbreakers == []


def test_missing_location_is_rejected() -> None:
    data = _minimal()
    del data["location"]

    with pytest.raises(ValidationError, match="location"):
        Profile.model_validate(data)


def test_unknown_key_is_rejected() -> None:
    data = _minimal()
    data["location"]["cities"] = ["San Jose"]

    with pytest.raises(ValidationError, match="cities"):
        Profile.model_validate(data)


def test_skill_in_two_levels_is_rejected() -> None:
    data = _minimal()
    data["skills"] = {"strong": ["Python"], "learning": ["python"]}

    with pytest.raises(ValidationError, match="'python' is in both 'strong' and 'learning'"):
        Profile.model_validate(data)


def test_unknown_timezone_is_rejected() -> None:
    data = _minimal()
    data["location"]["timezone"] = "PST"

    with pytest.raises(ValidationError, match="unknown timezone 'PST'"):
        Profile.model_validate(data)


@pytest.mark.parametrize(
    ("location", "message"),
    [
        ({"work_modes": [], "remote_regions": ["US"]}, "work_modes is empty"),
        ({"work_modes": ["remote", "remote"], "remote_regions": ["US"]}, "repeated mode"),
        ({"work_modes": ["hybrid"]}, "office_cities is empty"),
        ({"work_modes": ["onsite"]}, "office_cities is empty"),
        ({"work_modes": ["remote"]}, "remote_regions is empty"),
        ({"work_modes": ["hybird"], "office_cities": ["San Jose"]}, "hybird"),
    ],
    ids=[
        "empty",
        "repeated",
        "hybrid-without-cities",
        "onsite-without-cities",
        "remote-without-regions",
        "unknown-mode",
    ],
)
def test_invalid_work_modes_are_rejected(location: dict[str, Any], message: str) -> None:
    data = _minimal()
    data["location"] = location

    with pytest.raises(ValidationError, match=message):
        Profile.model_validate(data)


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_profile(tmp_path / "missing.yaml")


def test_empty_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "profile.yaml"
    path.write_text("")

    with pytest.raises(ValidationError):
        load_profile(path)


def test_default_path_comes_from_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "custom.yaml"
    path.write_text(yaml.safe_dump(_minimal()), encoding="utf-8")
    monkeypatch.setenv("PROFILE_PATH", str(path))
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")

    get_settings.cache_clear()
    try:
        profile = load_profile()
    finally:
        get_settings.cache_clear()

    assert profile.candidate.name == "Test"


@pytest.mark.parametrize(
    ("title", "kept"),
    [
        ("Senior Backend Engineer", True),
        ("Principal Engineer", True),
        ("Forward Deployed Strategist", True),
        ("Member of Technical Staff, Backend", True),
        ("Engineering Manager, Platform", False),
        ("Director of Engineering", False),
        ("Head of Developer Relations", False),
        ("Enterprise Account Executive", False),
        ("VPN Engineer", True),
    ],
)
def test_title_filter(title: str, kept: bool) -> None:
    roles = TargetRoles(
        exclude_titles=["Manager", "Director", "VP", "Head of"],
        include_title_keywords=["engineer", "developer", "technical staff", "forward deployed"],
    )

    assert roles.title_matches(title) is kept


def test_empty_keep_list_keeps_every_title_not_excluded() -> None:
    roles = TargetRoles(exclude_titles=["Manager"])

    assert roles.title_matches("Account Executive")
    assert not roles.title_matches("Product Manager")


@pytest.mark.parametrize(
    "tiers",
    [
        {"preferred": ["Backend engineering"], "also_open_to": ["backend engineering"]},
        {"also_open_to": ["DevOps"], "avoid": ["devops"]},
    ],
)
def test_role_category_in_two_tiers_is_rejected(tiers: dict[str, list[str]]) -> None:
    data = _minimal()
    data["target_roles"] = {"role_categories": tiers}
    with pytest.raises(ValidationError, match="is in both"):
        Profile.model_validate(data)
