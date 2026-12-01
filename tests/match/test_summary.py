from pathfinder.extract.requirements import JobRequirements
from pathfinder.match.summary import profile_summary, requirements_summary
from pathfinder.profile import Profile


def test_full_summary() -> None:
    req = JobRequirements(
        role_categories=["backend engineering"],
        primary_role_areas=["Building REST APIs", "Postgres performance tuning"],
        required_skills=[["Python"], ["Go", "Rust"]],
        domain=["developer tools"],
    )
    assert requirements_summary("  Backend Engineer ", req) == (
        "Backend Engineer. Role: backend engineering. "
        "Work: Building REST APIs; Postgres performance tuning. "
        "Skills: Python, Go or Rust. Domain: developer tools."
    )


def test_empty_parts_are_skipped() -> None:
    req = JobRequirements(domain=["AI safety research"])
    assert requirements_summary("General Interest", req) == (
        "General Interest. Domain: AI safety research."
    )


def test_optional_and_yes_no_fields_are_left_out() -> None:
    req = JobRequirements(
        nice_to_have_skills=["Kafka"],
        secondary_role_areas=["Mentoring"],
        work_modes=["remote"],
        visa_sponsorship=True,
        salary_min=150000,
        salary_max=200000,
        salary_currency="USD",
    )
    assert requirements_summary("Engineer", req) == "Engineer."


def test_profile_summary_has_the_posting_summary_shape() -> None:
    profile = Profile.model_validate(
        {
            "candidate": {"name": "Test", "years_experience": 3},
            "location": {"work_modes": ["remote"], "remote_regions": ["US"]},
            "target_roles": {
                "titles": ["Backend Engineer", "AI Engineer"],
                "role_categories": {
                    "preferred": ["backend engineering"],
                    "also_open_to": ["forward deployed engineering"],
                },
                "work_areas": ["Building APIs", "Designing distributed systems"],
            },
            "skills": {"strong": ["Go"], "learning": ["RAG"], "past": ["Java"]},
            "company_preferences": {"domains_of_interest": ["developer tools"]},
        }
    )
    assert profile_summary(profile) == (
        "Backend Engineer / AI Engineer. "
        "Role: backend engineering, forward deployed engineering. "
        "Work: Building APIs; Designing distributed systems. "
        "Skills: Go, RAG. Domain: developer tools."
    )


def test_profile_summary_without_role_or_work() -> None:
    profile = Profile.model_validate(
        {
            "candidate": {"name": "Test", "years_experience": 3},
            "location": {"work_modes": ["remote"], "remote_regions": ["US"]},
            "target_roles": {"titles": ["Backend Engineer"]},
        }
    )
    assert profile_summary(profile) == "Backend Engineer."
