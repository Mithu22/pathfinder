"""score_fit: one posting's fit, 0-100, from stored facts and the profile's preferences.

Pure arithmetic over things already stored (the extraction, Claude's skill matches, the
similarity score), so re-scoring with new weights is free. Every part is kept on the
result, so the reasons can say exactly why a posting ranked where it did.
"""

from dataclasses import dataclass, field

from pathfinder.extract.requirements import JobRequirements
from pathfinder.match.filters import mentions_any
from pathfinder.match.skills import NiceMatch, RequiredMatch, SkillMatches
from pathfinder.profile import Profile

# Tuned with the fit eval (2026-11-24, 36 hand-labelled postings): from 35/25/25/15 and
# learning 0.6, which put 13 "yes" in the top 20; these put 14.
WEIGHTS = {"skills": 30, "role": 25, "similarity": 30, "experience": 15}
ROLE_TIER = {"preferred": 1.0, "also_open_to": 0.5}
AVOID_PENALTY = 15
LEVEL = {"strong": 1.0, "learning": 0.5, "past": 0.3}
RELATED_WEIGHT = 1.0  # lenient: a close equivalent counts fully (try lower in the fit eval)
NICE_BONUS_EACH, NICE_BONUS_MAX = 1, 5
NO_SKILLS_LISTED = 0.5  # nothing to judge: neutral, not "you have everything"
# Experience: a posting's minimum years inside this band fits fully. Below it, the role may
# be more junior (often just a floor, so half credit); above it, likely out of reach.
EXPERIENCE_BAND = (4, 7)
BELOW_BAND, ABOVE_BAND = 0.5, 0.25


@dataclass
class FitScore:
    total: float
    skills: float  # each part 0-1 before weighting
    role: float
    similarity: float
    experience: float
    bonus: int
    avoided: bool
    role_match: str | None  # the posting category that set the role score
    matched: list[str] = field(default_factory=list)  # "AWS (related: Azure)"
    missing: list[str] = field(default_factory=list)  # required groups with no match


def _skill_levels(profile: Profile) -> dict[str, float]:
    s = profile.skills
    return {
        **{k: LEVEL["past"] for k in s.past},
        **{k: LEVEL["learning"] for k in s.learning},
        **{k: LEVEL["strong"] for k in s.strong},
    }


def _credit(m: RequiredMatch | NiceMatch, levels: dict[str, float]) -> float:
    if m.matched_skill is None:
        return 0.0
    weight = RELATED_WEIGHT if m.match_type == "related" else 1.0
    return levels.get(m.matched_skill, 0.0) * weight


def _describe(asked: str, m: RequiredMatch | NiceMatch) -> str:
    if m.match_type == "related":
        return f"{asked} (related: {m.matched_skill})"
    return asked if m.matched_skill == asked else f"{asked} (via {m.matched_skill})"


def role_score(req: JobRequirements, profile: Profile) -> tuple[float, str | None, bool]:
    """Best tier among the posting's categories, the category that set it, and avoid."""
    tiers = profile.target_roles.role_categories
    best, best_category = 0.0, None
    for category in req.role_categories:
        for tier, value in ROLE_TIER.items():
            if value > best and mentions_any(category, getattr(tiers, tier)):
                best, best_category = value, category
    avoided = any(mentions_any(c, tiers.avoid) for c in req.role_categories)
    return best, best_category, avoided


def experience_score(req: JobRequirements) -> float:
    years = req.min_years_experience
    if years is None:
        return 1.0  # not stated
    low, high = EXPERIENCE_BAND
    if years < low:
        return BELOW_BAND
    return 1.0 if years <= high else ABOVE_BAND


def skill_score(matches: SkillMatches, profile: Profile) -> tuple[float, int, list[str], list[str]]:
    """The skills part (0-1), the nice-to-have bonus, and what matched / is missing."""
    levels = _skill_levels(profile)
    matched = [_describe(" or ".join(m.group), m) for m in matches.required if m.matched_skill] + [
        _describe(m.skill, m) for m in matches.nice_to_have if m.matched_skill
    ]
    missing = [" or ".join(m.group) for m in matches.required if not m.matched_skill]
    if matches.required:
        score = sum(_credit(m, levels) for m in matches.required) / len(matches.required)
        # Each of the candidate's skills earns the bonus once, and not at all if it already
        # met a required group: Azure matching AWS, Azure and GCP is one skill, not three.
        used = {m.matched_skill for m in matches.required if m.matched_skill}
        extra = {m.matched_skill for m in matches.nice_to_have if m.matched_skill} - used
        bonus = min(len(extra) * NICE_BONUS_EACH, NICE_BONUS_MAX)
    elif matches.nice_to_have:
        # Nothing marked required (some companies list every skill as a plus): judge on these.
        score = sum(_credit(m, levels) for m in matches.nice_to_have) / len(matches.nice_to_have)
        bonus = 0
    else:
        score, bonus = NO_SKILLS_LISTED, 0
    return score, bonus, matched, missing


def score_fit(
    req: JobRequirements, matches: SkillMatches, similarity: float, profile: Profile
) -> FitScore:
    """similarity must already be rescaled to 0-1 across the postings being ranked."""
    skills, bonus, matched, missing = skill_score(matches, profile)
    role, role_match, avoided = role_score(req, profile)
    experience = experience_score(req)
    total = (
        WEIGHTS["skills"] * skills
        + WEIGHTS["role"] * role
        + WEIGHTS["similarity"] * similarity
        + WEIGHTS["experience"] * experience
        + bonus
        - (AVOID_PENALTY if avoided else 0)
    )
    return FitScore(
        total=max(0.0, min(100.0, total)),
        skills=skills,
        role=role,
        similarity=similarity,
        experience=experience,
        bonus=bonus,
        avoided=avoided,
        role_match=role_match,
        matched=matched,
        missing=missing,
    )


def rescale(values: dict[int, float]) -> dict[int, float]:
    """Spread raw similarities to 0-1: lowest -> 0, highest -> 1 (all equal -> 0.5)."""
    if not values:
        return {}
    low, high = min(values.values()), max(values.values())
    if high == low:
        return dict.fromkeys(values, 0.5)
    return {k: (v - low) / (high - low) for k, v in values.items()}
