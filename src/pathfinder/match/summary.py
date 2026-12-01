"""The short text embedded for each posting: what the job is, without the company boilerplate.

Built from the title and the extracted requirements, so it fits the embedding model's
512-token limit (measured on 405 postings: median 154 tokens, longest 347). Optional items
(nice-to-haves, secondary areas) and yes/no facts (location, visa, salary) are left out:
the scorer checks those exactly, and extra text would blur the vector.
"""

from pathfinder.extract.requirements import JobRequirements
from pathfinder.profile import Profile


def requirements_summary(title: str, req: JobRequirements) -> str:
    """'Title. Role: ... Work: ... Skills: ... Domain: ...', skipping empty parts."""
    parts = [f"{title.strip()}."]
    if req.role_categories:
        parts.append(f"Role: {', '.join(req.role_categories)}.")
    if req.primary_role_areas:
        parts.append(f"Work: {'; '.join(req.primary_role_areas)}.")
    if req.required_skills:
        # A group of alternatives reads as "Go or Rust".
        parts.append(f"Skills: {', '.join(' or '.join(group) for group in req.required_skills)}.")
    if req.domain:
        parts.append(f"Domain: {', '.join(req.domain)}.")
    return " ".join(parts)


def profile_summary(profile: Profile) -> str:
    """The search query: the profile written in the same shape as a posting summary.

    Same order as requirements_summary (titles, Role, Work, Skills, Domain). Learning skills
    are included (the pivot is toward AI work); past skills are not.
    """
    parts = []
    roles = profile.target_roles
    if roles.titles:
        parts.append(f"{' / '.join(roles.titles)}.")
    # Both tiers: search should find every acceptable role; the scorer applies the preference.
    categories = roles.role_categories.preferred + roles.role_categories.also_open_to
    if categories:
        parts.append(f"Role: {', '.join(categories)}.")
    if roles.work_areas:
        parts.append(f"Work: {'; '.join(roles.work_areas)}.")
    skills = profile.skills.strong + profile.skills.learning
    if skills:
        parts.append(f"Skills: {', '.join(skills)}.")
    if profile.company_preferences.domains_of_interest:
        parts.append(f"Domain: {', '.join(profile.company_preferences.domains_of_interest)}.")
    return " ".join(parts)
