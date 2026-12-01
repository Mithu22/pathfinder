"""pathfinder score: rank open postings by fit and print the top ones.

Reads only stored data (extractions, skill matches, embeddings) plus the profile, so it is
free and can be re-run after any change to the weights or the profile's preferences.
Postings that fail a hard filter, or have no stored skill match yet, are left out (and
counted), so run pathfinder-match-skills first after new postings arrive.
"""

import argparse
from dataclasses import dataclass

import anthropic
from sqlalchemy import select
from sqlalchemy.orm import Session

from pathfinder.config import get_settings
from pathfinder.db import get_session
from pathfinder.extract.requirements import JobRequirements
from pathfinder.extract.run import cost_usd
from pathfinder.match.filters import hard_filters
from pathfinder.match.reasons import PostingReason, ReasonsError, posting_facts, write_reasons
from pathfinder.match.score import AVOID_PENALTY, FitScore, rescale, score_fit
from pathfinder.match.search import search_similar
from pathfinder.match.skills import MODEL, SkillMatches
from pathfinder.models import Posting, PostingRequirements, PostingSkillMatch
from pathfinder.profile import Profile, load_profile
from pathfinder.report import StepReport, fits_budget

# Tokens per posting for a reasons call, measured 2026-11-23 (20 postings: 4,524 in / 1,639 out).
REASONS_INPUT_EACH, REASONS_OUTPUT_EACH = 230, 85


@dataclass
class Ranked:
    posting: Posting
    req: JobRequirements
    matches: SkillMatches
    fit: FitScore


def rank(session: Session, profile: Profile) -> tuple[list[Ranked], dict[str, int]]:
    """Every scorable open posting, best first, and counts of what was left out."""
    rows = session.execute(
        select(Posting, PostingRequirements, PostingSkillMatch)
        .join(PostingRequirements, PostingRequirements.posting_id == Posting.id)
        .outerjoin(PostingSkillMatch, PostingSkillMatch.posting_id == Posting.id)
        .where(Posting.closed_at.is_(None), PostingRequirements.requirements.is_not(None))
    ).all()
    raw_similarity = {p.id: sim for p, sim in search_similar(session, profile, k=10_000)}
    counts = {"open": len(rows), "excluded": 0, "no skill match": 0, "no embedding": 0}
    candidates = []
    for posting, extraction, skill_match in rows:
        req = JobRequirements.model_validate(extraction.requirements)
        if not hard_filters(posting.title, req, profile).passed:
            counts["excluded"] += 1
        elif skill_match is None or skill_match.result is None:
            counts["no skill match"] += 1
        elif posting.id not in raw_similarity:
            counts["no embedding"] += 1
        else:
            candidates.append((posting, req, SkillMatches.model_validate(skill_match.result)))
    # Rescale across the postings actually being ranked, so similarity spreads over 0-1.
    similarity = rescale({p.id: raw_similarity[p.id] for p, _, _ in candidates})
    ranked = [
        Ranked(p, req, m, score_fit(req, m, similarity[p.id], profile)) for p, req, m in candidates
    ]
    ranked.sort(key=lambda r: r.fit.total, reverse=True)
    return ranked, counts


def top_reasons(ranked: list[Ranked], profile: Profile) -> tuple[dict[int, PostingReason], float]:
    """One Claude call for the shown postings, and its cost; on failure, print why."""
    facts = {
        r.posting.id: posting_facts(
            r.posting, r.fit, r.matches, r.req.min_years_experience, profile
        )
        for r in ranked
    }
    client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key)
    try:
        reasons, tokens_in, tokens_out = write_reasons(client, facts)
    except ReasonsError as e:
        print(f"(reasons unavailable: {e})\n")
        return {}, 0.0
    cost = cost_usd(tokens_in, tokens_out, model=MODEL)
    print(f"reasons: {tokens_in:,} input, {tokens_out:,} output tokens = ${cost:.2f}\n")
    return reasons, cost


def estimated_reasons_cost(n: int) -> float:
    return cost_usd(REASONS_INPUT_EACH * n, REASONS_OUTPUT_EACH * n, model=MODEL)


def run(top: int, with_reasons: bool, budget: float | None = None) -> StepReport:
    """budget: skip the reasons call if its estimate would take spending above it."""
    profile = load_profile()
    with get_session() as session:
        ranked, counts = rank(session, profile)
        reasons: dict[int, PostingReason] = {}
        cost = 0.0
        shown = ranked[:top]
        if with_reasons and not fits_budget(0.0, estimated_reasons_cost(len(shown)), budget):
            print(f"(reasons skipped: ~${estimated_reasons_cost(len(shown)):.2f} is over budget)\n")
            with_reasons = False
        if with_reasons:
            reasons, cost = top_reasons(shown, profile)
        left_out = ", ".join(f"{v} {k}" for k, v in counts.items() if k != "open" and v)
        print(f"{counts['open']} open postings · {len(ranked)} ranked · left out: {left_out}")
        print("Note: most postings don't mention visa sponsorship; no visa mark means ask.\n")
        print("  #  score  skill role  sim   exp  +/-  company      title")
        for i, r in enumerate(ranked[:top], 1):
            f = r.fit
            adj = f"+{f.bonus}" + (f"-{AVOID_PENALTY}" if f.avoided else "")
            visa = "  ✅ sponsors visas" if r.req.visa_sponsorship else ""
            print(
                f"{i:3}  {f.total:5.1f}  {f.skills:4.2f}  {f.role:3.1f}  {f.similarity:4.2f}"
                f"  {f.experience:4.2f}  {adj:4} {r.posting.company[:12]:12} "
                f"{r.posting.title[:55]}{visa}"
            )
            if reason := reasons.get(r.posting.id):
                for line in reason.fits:
                    print(f"         ✅ {line}")
                for line in reason.watch:
                    print(f"         ⚠️  {line}")
        left_out_total = counts["excluded"] + counts["no skill match"] + counts["no embedding"]
        return StepReport(
            done=len(ranked),
            cost=cost,
            detail=f"{len(ranked)} ranked, {left_out_total} left out"
            + (f", reasons for top {len(reasons)}" if reasons else ""),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank open postings by fit.")
    parser.add_argument("--top", type=int, default=20, help="how many to show (default 20)")
    parser.add_argument(
        "--reasons",
        action="store_true",
        help="have Claude write short reasons for the postings shown (one call, a few cents)",
    )
    args = parser.parse_args()
    run(top=args.top, with_reasons=args.reasons)
