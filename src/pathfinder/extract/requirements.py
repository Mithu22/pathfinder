from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pathfinder.profile import WorkMode


class JobRequirements(BaseModel):
    """What one job posting asks for, as stated in the posting. Nothing is inferred."""

    # The serialization schema (what Claude is sent) lists every field as required,
    # as strict tool use demands; defaults still apply when validating.
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_serialization_defaults_required=True,
    )

    required_skills: list[list[str]] = Field(
        default_factory=list,
        description=(
            "Technologies the posting requires: languages, frameworks, platforms, tools, "
            "kinds of technology ('infrastructure-as-code'), and named methods or algorithms "
            "('RAG', 'OCR', 'consensus protocols (Raft, Paxos)'). Test: if it could go on a "
            "resume's skills line and be asked about as 'have you used X?', it is a "
            "technology; if it names a field or a kind of work ('ML infrastructure', "
            "'networking fundamentals', 'distributed systems'), it goes in "
            "primary_role_areas. Groups of alternatives: each inner list is met by any one "
            "of its items; a technology required on its own is a group of one. 'X and Y' -> "
            "[['X'], ['Y']]; 'X, Y, or Z' or 'X and/or Y' -> [['X', 'Y', 'Z']] ('SQL or "
            "Python' -> [['SQL', 'Python']]). "
            "A kind of technology with examples ('e.g.', 'such as', 'like', examples in "
            "brackets) or an open-ended list ('or a comparable language', 'or similar') is "
            "ONE item in the posting's words with the examples kept: 'cloud platforms "
            "(e.g. AWS, GCP, Azure)', 'monitoring tools such as Prometheus and Grafana' -> "
            "[['monitoring tools (e.g. Prometheus, Grafana)']], 'Rust, Go, C++, or a "
            "comparable language' -> [['programming language (e.g. Rust, Go, C++, or "
            "comparable)']]. When 'preferably' narrows a requirement ('SQL, "
            "preferably MySQL'), the general requirement goes here ('SQL', or 'programming "
            "language' for 'developer, preferably fluent in X') and the preferred specifics "
            "in nice_to_have_skills. If there is no requirements section, technologies "
            "named in the responsibilities count as required. Use the posting's wording. "
            "Never: years of experience, degrees, soft skills."
        ),
    )
    nice_to_have_skills: list[str] = Field(
        default_factory=list,
        description=(
            "Technologies the posting marks as optional: 'bonus', 'nice to have', "
            "'preferred', 'a plus', 'ideally ... a portion of these'. Same technology test "
            "as required_skills: fields, 'fundamentals' and kinds of work go in "
            "secondary_role_areas, not here. Flat list, one item each, in the posting's "
            "wording without its annotations ('Pulumi: IaC' -> 'Pulumi'); kinds of "
            "technology with examples stay one item ('cloud platforms (AWS, GCP, Azure)'). "
            "A technology appears in at most one skills list: if it is required anywhere, "
            "it goes in required_skills only."
        ),
    )
    primary_role_areas: list[str] = Field(
        default_factory=list,
        description=(
            "The core areas of work the role centers on or requires, from the "
            "responsibilities and the required qualifications. Each item is a short phrase "
            "naming a kind of work or expertise, usually with a verb: 'Postgres "
            "performance tuning at scale', 'Troubleshooting infrastructure and performance "
            "issues', 'Managing large enterprise accounts'. Not bare nouns ('Enterprise "
            "accounts'), not full sentences, not soft skills or personal qualities."
        ),
    )
    secondary_role_areas: list[str] = Field(
        default_factory=list,
        description=(
            "Areas of work or industry experience the posting marks as optional, preferred "
            "or a plus, e.g. 'Managing security certificates', 'Working in the robotics "
            "industry'. Same style as primary_role_areas."
        ),
    )
    role_categories: list[str] = Field(
        default_factory=list,
        description=(
            "One or two short labels (1-3 words each) for the kind of role, as a recruiter "
            "would name it, regardless of the job title, e.g. 'backend engineering', "
            "'customer-facing engineering', 'customer support', 'data engineering'. "
            "Name what the role is, not one of its activities: an ML engineer who writes "
            "content is 'ML engineering'. Not the industry: that belongs in domain."
        ),
    )
    min_years_experience: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Minimum years of experience asked for, as a whole number: '5+ years' -> 5, "
            "'3-5 years' -> 3, '0-2 years' -> 0. A statement like '7+ years in security or "
            "software development' sets only this number; its fields are not skills. "
            "Null if no number is stated."
        ),
    )
    max_years_experience: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Upper end of the years-of-experience range, only when the posting states "
            "one: '3-5 years' -> 5, '0-2 years' -> 2. Null for open-ended asks like "
            "'5+ years', or if no number is stated."
        ),
    )
    seniority: str | None = Field(
        default=None,
        description=(
            "Seniority level as written in the title or text (e.g. 'Senior', 'Staff', "
            "'II', 'Senior/Staff'), including ranges ('from mid-level to senior' -> "
            "'mid-level to senior'). Role types such as 'manager' are not levels. "
            "Null if none is stated."
        ),
    )
    work_modes: list[WorkMode] = Field(
        default_factory=list,
        description=(
            "Every work arrangement the posting allows. 'onsite' = in an office full-time "
            "('in office', 'in-person', 'on-site', '5 days a week in office'). 'hybrid' = "
            "part of the week in an office ('3 days/week in office', 'in office Tue-Thu'). "
            "'remote' = no regular office attendance; occasional meetups ('quarterly "
            "onsites', 'team offsites') still count as remote. Include all that apply "
            "('hybrid in SF or remote in the US' -> hybrid and remote). These words must "
            "describe where employees work: 'hybrid bare-metal/cloud environment' is "
            "infrastructure, not a work mode. Empty if the posting doesn't state an "
            "arrangement, including vague flexibility ('flexibility in terms of remote "
            "work') and a city given with no arrangement."
        ),
    )
    office_locations: list[str] = Field(
        default_factory=list,
        description=(
            "Cities or metro areas of the role's offices (e.g. 'San Francisco', 'New "
            "York'), including a posting's location line that names a city, even when no "
            "work arrangement is stated. Empty only if no city is named (e.g. remote-only "
            "roles)."
        ),
    )
    remote_regions: list[str] = Field(
        default_factory=list,
        description=(
            "Where remote employees may work from, as stated (e.g. 'US', 'Canada', "
            "'EU', 'Global'), including time-zone limits as written ('UTC-3 to UTC-8', "
            "'Western Time Zone'). This is about the employee's location, not the "
            "company's headquarters. If the title and the body disagree, follow the body. "
            "Empty if the role isn't remote or no region is given."
        ),
    )
    travel_required: bool | None = Field(
        default=None,
        description=(
            "True if the posting says the role involves travel (any amount), false if "
            "it says there is no travel, null if travel isn't mentioned. Company "
            "off-sites and annual retreats are not job travel."
        ),
    )
    visa_sponsorship: bool | None = Field(
        default=None,
        description=(
            "True if the posting says it sponsors work visas, false if it says it does "
            "not (e.g. 'unable to sponsor', 'must be authorized to work without "
            "sponsorship'), null if sponsorship isn't mentioned. E-Verify or other "
            "employment-eligibility checks are not sponsorship, and 'executive sponsors' "
            "are people, not visas."
        ),
    )
    domain: list[str] = Field(
        default_factory=list,
        description=(
            "What the company as a whole builds or the industry it serves (e.g. 'developer "
            "tools', 'healthcare', 'LLM platforms'), not the focus of this team or role "
            "(an internal-tools role at a database company -> 'database platform'). "
            "Short phrases, one per item."
        ),
    )
    salary_min: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Low end of the yearly base pay range, as a whole number (185000, not "
            "'185k'). If several ranges are listed, use the one for the US / San "
            "Francisco Bay Area; if none is for the US, use the first listed. A single "
            "figure goes in both salary_min and salary_max. Null if no yearly pay is "
            "given, or pay is hourly only. Ignore equity, bonuses and benefits; funding "
            "rounds, deal sizes (ACV, ARR) and budgets are not pay."
        ),
    )
    salary_max: int | None = Field(
        default=None,
        ge=0,
        description="High end of the same yearly base pay range as salary_min.",
    )
    salary_currency: str | None = Field(
        default=None,
        description=(
            "Three-letter currency code of that pay range (e.g. 'USD', 'CAD'). "
            "Null if there is no pay range."
        ),
    )

    @model_validator(mode="after")
    def _no_empty_skill_groups(self) -> Self:
        if any(not group for group in self.required_skills):
            raise ValueError("required_skills contains an empty group")
        return self

    @model_validator(mode="after")
    def _years_range_in_order(self) -> Self:
        if (
            self.min_years_experience is not None
            and self.max_years_experience is not None
            and self.min_years_experience > self.max_years_experience
        ):
            raise ValueError(
                f"min_years_experience ({self.min_years_experience}) is greater than "
                f"max_years_experience ({self.max_years_experience})"
            )
        return self

    @model_validator(mode="after")
    def _salary_range_in_order(self) -> Self:
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError(
                f"salary_min ({self.salary_min}) is greater than salary_max ({self.salary_max})"
            )
        return self
