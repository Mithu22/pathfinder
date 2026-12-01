import re
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pathfinder.config import get_settings


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Candidate(_Section):
    name: str
    years_experience: float = Field(ge=0)
    background: str = ""
    current_status: str = ""
    needs_visa_sponsorship: bool = False


class RoleCategories(_Section):
    # Tiers, so the scorer can rank preferred kinds of role above acceptable ones and push
    # unwanted ones down.
    preferred: list[str] = []
    also_open_to: list[str] = []
    avoid: list[str] = []

    @model_validator(mode="after")
    def _no_category_in_two_tiers(self) -> Self:
        seen: dict[str, str] = {}
        for tier in ("preferred", "also_open_to", "avoid"):
            for category in getattr(self, tier):
                key = category.casefold()
                if key in seen and seen[key] != tier:
                    raise ValueError(
                        f"role category {category!r} is in both {seen[key]!r} and {tier!r}"
                    )
                seen[key] = tier
        return self


class TargetRoles(_Section):
    titles: list[str] = []
    must_have_seniority: list[str] = []
    exclude_titles: list[str] = []
    # A title must contain one of these to be worth extracting (empty = keep every title).
    include_title_keywords: list[str] = []
    # Kinds of role and day-to-day work wanted, written like a posting's "Role:" / "Work:".
    role_categories: RoleCategories = Field(default_factory=RoleCategories)
    work_areas: list[str] = []

    def title_matches(self, title: str) -> bool:
        """Cheap pre-filter: an included keyword anywhere, and no excluded word or phrase."""
        text = title.casefold()
        if self.include_title_keywords and not any(
            k.casefold() in text for k in self.include_title_keywords
        ):
            return False
        # Whole words only, so "VP" doesn't match "VPN Engineer".
        return not any(
            re.search(rf"\b{re.escape(word.casefold())}\b", text) for word in self.exclude_titles
        )


class Skills(_Section):
    strong: list[str] = []
    learning: list[str] = []
    past: list[str] = []

    @model_validator(mode="after")
    def _no_skill_in_two_levels(self) -> Self:
        # Each bucket is a proficiency level, so a skill belongs in at most one.
        seen: dict[str, str] = {}
        for level in ("strong", "learning", "past"):
            for skill in getattr(self, level):
                key = skill.casefold()
                if key in seen and seen[key] != level:
                    raise ValueError(f"skill {skill!r} is in both {seen[key]!r} and {level!r}")
                seen[key] = level
        return self


class CompanyPreferences(_Section):
    stage: list[str] = []
    size_preference: str = ""
    domains_of_interest: list[str] = []
    target_companies: list[str] = []


WorkMode = Literal["remote", "hybrid", "onsite"]


class Location(_Section):
    # Acceptable modes, most preferred first.
    work_modes: list[WorkMode] = ["remote"]
    # Hybrid / onsite: the office must be in one of these.
    office_cities: list[str] = []
    # Remote: the role must allow working from one of these.
    remote_regions: list[str] = []
    travel_ok: bool = False
    timezone: str = ""

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        if value:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError(f"unknown timezone {value!r}") from None
        return value

    @model_validator(mode="after")
    def _valid_work_modes(self) -> Self:
        if not self.work_modes:
            raise ValueError("work_modes is empty; list at least one acceptable mode")
        if len(set(self.work_modes)) != len(self.work_modes):
            raise ValueError(f"work_modes has a repeated mode: {self.work_modes}")
        if {"hybrid", "onsite"} & set(self.work_modes) and not self.office_cities:
            raise ValueError("work_modes includes hybrid or onsite but office_cities is empty")
        if "remote" in self.work_modes and not self.remote_regions:
            raise ValueError("work_modes includes remote but remote_regions is empty")
        return self


class Profile(_Section):
    candidate: Candidate
    target_roles: TargetRoles = Field(default_factory=TargetRoles)
    skills: Skills = Field(default_factory=Skills)
    company_preferences: CompanyPreferences = Field(default_factory=CompanyPreferences)
    location: Location
    dealbreakers: list[str] = []
    notes: str = ""


def load_profile(path: Path | None = None) -> Profile:
    if path is None:
        path = get_settings().profile_path
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return Profile.model_validate(data)
