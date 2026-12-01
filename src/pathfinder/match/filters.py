"""Hard filters: a posting that fails one is not an option at all, whatever its score.

Each check returns why a posting is excluded (empty = it passes). Facts a posting doesn't
state never exclude it: an unmentioned visa policy becomes a flag to ask about instead.
"""

import re
from dataclasses import dataclass, field

from pathfinder.extract.requirements import JobRequirements
from pathfinder.profile import Profile


def mentions_any(text: str, names: list[str]) -> bool:
    """True if any name appears in text as whole words, ignoring case ("US" not in "Australia")."""
    folded = text.casefold()
    return any(re.search(rf"\b{re.escape(name.casefold())}\b", folded) for name in names)


@dataclass
class FilterResult:
    excluded: list[str] = field(default_factory=list)  # reasons; empty = passes
    flags: list[str] = field(default_factory=list)  # passes, but worth checking

    @property
    def passed(self) -> bool:
        return not self.excluded


def location_reason(req: JobRequirements, profile: Profile) -> str | None:
    """Why the location rules out this posting, or None if some option works."""
    loc = profile.location
    office_ok = any(mentions_any(city, loc.office_cities) for city in req.office_locations)
    region_ok = any(mentions_any(region, loc.remote_regions) for region in req.remote_regions)

    if not req.work_modes:
        # No arrangement stated: judge by the places that are named, if any.
        if not req.office_locations and not req.remote_regions:
            return None
        if office_ok or region_ok:
            return None
        return f"no work mode stated, and none of {req.office_locations + req.remote_regions} fits"

    remote_ok = "remote" in req.work_modes and "remote" in loc.work_modes
    if remote_ok and (not req.remote_regions or region_ok):
        return None
    in_office = [m for m in req.work_modes if m != "remote" and m in loc.work_modes]
    if in_office and (not req.office_locations or office_ok):
        return None

    where = ", ".join(req.office_locations + req.remote_regions) or "unspecified places"
    return f"{'/'.join(req.work_modes)} in {where}: none of it fits your location"


def hard_filters(title: str, req: JobRequirements, profile: Profile) -> FilterResult:
    result = FilterResult()
    if not profile.target_roles.title_matches(title):
        result.excluded.append(f"title {title!r} is on the skip list or has no keep word")
    if profile.candidate.needs_visa_sponsorship:
        if req.visa_sponsorship is False:
            result.excluded.append("says it does not sponsor visas")
        elif req.visa_sponsorship is None:
            result.flags.append("sponsorship not mentioned: ask")
    if reason := location_reason(req, profile):
        result.excluded.append(reason)
    return result
