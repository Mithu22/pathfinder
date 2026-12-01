import pytest
from pydantic import ValidationError

from pathfinder.extract.requirements import JobRequirements


def test_defaults_mean_not_mentioned() -> None:
    req = JobRequirements()

    assert req.required_skills == []
    assert req.work_modes == []
    assert req.min_years_experience is None
    assert req.visa_sponsorship is None
    assert req.salary_min is None


def test_realistic_posting_validates() -> None:
    req = JobRequirements.model_validate(
        {
            "required_skills": [["Python"], ["FastAPI", "Django"], ["PostgreSQL"]],
            "nice_to_have_skills": ["Kubernetes"],
            "primary_role_areas": ["Building backend APIs", "Troubleshooting production issues"],
            "secondary_role_areas": ["Working in the robotics industry"],
            "role_categories": ["backend engineering"],
            "min_years_experience": 3,
            "max_years_experience": 5,
            "seniority": "Senior",
            "work_modes": ["hybrid", "remote"],
            "office_locations": ["San Francisco"],
            "remote_regions": ["US"],
            "travel_required": True,
            "visa_sponsorship": False,
            "domain": ["developer tools"],
            "salary_min": 185000,
            "salary_max": 230000,
            "salary_currency": "USD",
        }
    )

    assert req.required_skills[1] == ["FastAPI", "Django"]
    assert req.max_years_experience == 5
    assert req.primary_role_areas == ["Building backend APIs", "Troubleshooting production issues"]
    assert req.role_categories == ["backend engineering"]
    assert req.work_modes == ["hybrid", "remote"]
    assert req.visa_sponsorship is False
    assert req.salary_max == 230000


def test_zero_years_is_kept_distinct_from_not_mentioned() -> None:
    req = JobRequirements.model_validate({"min_years_experience": 0})

    assert req.min_years_experience == 0


def test_open_ended_years_has_no_max() -> None:
    req = JobRequirements.model_validate({"min_years_experience": 5})

    assert req.max_years_experience is None


def test_years_min_above_max_is_rejected() -> None:
    with pytest.raises(ValidationError, match="min_years_experience .* is greater than"):
        JobRequirements.model_validate({"min_years_experience": 5, "max_years_experience": 2})


def test_empty_skill_group_is_rejected() -> None:
    with pytest.raises(ValidationError, match="empty group"):
        JobRequirements.model_validate({"required_skills": [["Python"], []]})


def test_flat_skill_list_is_rejected() -> None:
    # The old flat shape must fail loudly rather than be misread.
    with pytest.raises(ValidationError):
        JobRequirements.model_validate({"required_skills": ["Python", "Go"]})


def test_one_sided_salary_is_allowed() -> None:
    req = JobRequirements.model_validate({"salary_max": 200000, "salary_currency": "USD"})

    assert req.salary_min is None
    assert req.salary_max == 200000


def test_salary_min_above_max_is_rejected() -> None:
    with pytest.raises(ValidationError, match="salary_min .* is greater than salary_max"):
        JobRequirements.model_validate({"salary_min": 300000, "salary_max": 200000})


@pytest.mark.parametrize(
    "field", ["min_years_experience", "max_years_experience", "salary_min", "salary_max"]
)
def test_negative_numbers_are_rejected(field: str) -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        JobRequirements.model_validate({field: -1})


def test_unknown_work_mode_is_rejected() -> None:
    with pytest.raises(ValidationError, match="office"):
        JobRequirements.model_validate({"work_modes": ["office"]})


def test_unknown_key_is_rejected() -> None:
    with pytest.raises(ValidationError, match="salary"):
        JobRequirements.model_validate({"salary": 185000})


def test_every_field_has_a_description() -> None:
    # Descriptions are the per-field instructions Claude reads, so none may go missing.
    properties = JobRequirements.model_json_schema()["properties"]

    missing = [name for name, spec in properties.items() if not spec.get("description")]
    assert missing == []


def test_serialization_schema_is_strict_ready() -> None:
    # Strict tool use needs every field listed as required and no extra keys allowed.
    schema = JobRequirements.model_json_schema(mode="serialization")

    assert sorted(schema["required"]) == sorted(schema["properties"])
    assert schema["additionalProperties"] is False
