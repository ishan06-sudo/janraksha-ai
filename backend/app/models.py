from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Excerpt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=360)]
Category = Literal[
    "flood", "severe_weather", "fire", "road", "infrastructure", "medical",
    "stranded", "electrical", "relief", "gas", "earthquake", "chemical", "unknown",
]
Danger = Literal["trapped", "serious_injury", "active_fire", "rising_water", "live_electricity"]
Need = Literal["medical", "rescue", "shelter", "food", "water", "transport", "other"]
PriorityLevel = Literal["P0", "P1", "P2", "P3", "UNKNOWN"]
Intent = Literal["escape", "water_crossing", "electricity", "medical", "resources", "verify", "other"]
QuestionID = Literal["danger", "location", "breathing", "escape_obstructed", "electrical_contact"]
ClaimKind = Literal[
    "area_warning", "observed_condition", "person", "infrastructure", "instruction", "opinion",
    "resource", "hazard", "symptom", "timeline", "other",
]
SourceID = Literal["report-text", "image-1", "audio-1"]
WarningCategory = Literal["flood", "severe_weather", "fire"]
GeminiIssue = Literal[
    "missing_key", "credentials", "quota", "model_access", "request_rejected",
    "timeout", "connection", "upstream", "invalid_response",
]
FeedState = Literal["available", "partial", "stale", "unavailable", "disabled", "not_applicable"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Claim(StrictModel):
    kind: ClaimKind
    statement: Short
    source_id: SourceID
    excerpt: Excerpt
    # Structured warning claims need an independent user-provided geographic and date anchor.
    warning_category: WarningCategory | None


class Extraction(StrictModel):
    schema_version: Literal["1"]
    incident_category: Category
    original_language: Short
    normalized_summary: Excerpt
    transcript: Annotated[str, StringConstraints(min_length=1, max_length=2200)] | None
    image_observations: list[Short] = Field(max_length=5)
    reported_location: Short | None
    location_precision: Literal["unknown", "area", "landmark"]
    reported_event_time: datetime | None
    reported_people_affected: int | None = Field(ge=0, le=100000)
    reported_assistance_requirements: list[Need] = Field(max_length=7)
    reported_danger_signals: list[Danger] = Field(max_length=5)
    extracted_claims: list[Claim] = Field(max_length=8)
    conflicting_claims: list[tuple[Short, Short]] = Field(max_length=4)
    missing_information: list[Short] = Field(max_length=5)
    clarification_questions: list[Short] = Field(max_length=4)
    user_intent: Intent | None = None

    @field_validator("reported_event_time")
    @classmethod
    def validate_event_time(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.utcoffset() is None or value > datetime.now(UTC)):
            raise ValueError("event time needs a timezone and cannot be in the future")
        return value


class Submission(StrictModel):
    text: str = Field(default="", max_length=12000)
    location: str = Field(default="", max_length=120)
    # Entered explicitly by the reporter. Useful for exact official warning checks.
    warning_area: str = Field(default="", max_length=100)
    warning_date: str = Field(default="", max_length=10, pattern=r"^(?:\d{4}-\d{2}-\d{2})?$")
    language: Literal["auto", "English", "Hindi", "Odia", "Bengali", "Hinglish"] = "auto"
    consent: Literal[True]
    image: str | None = Field(default=None, max_length=4_200_000)
    audio: str | None = Field(default=None, max_length=4_300_000)

    @field_validator("consent", mode="before")
    @classmethod
    def require_explicit_true(cls, value: object) -> object:
        if value is not True:
            raise ValueError("explicit analysis consent is required")
        return value


class FeedAlert(StrictModel):
    external_id: str
    authority: str
    headline: str
    category: WarningCategory | None
    area: str
    severity: str
    effective: datetime
    expires: datetime
    url: str
    retrieved_at: datetime


class Feed(StrictModel):
    state: FeedState
    checked_at: datetime | None
    alerts: list[FeedAlert]
    attempted_at: datetime | None = None
    issue: Literal["network", "upstream", "format", "partial"] | None = None


class Evidence(StrictModel):
    claim: str
    excerpt: str
    state: Literal[
        "OFFICIALLY_CORROBORATED", "INDEPENDENTLY_CORROBORATED", "USER_REPORTED", "INFERRED",
        "UNVERIFIED", "CONTRADICTED", "STALE", "SOURCE_UNAVAILABLE",
    ]
    source_type: str
    source_id: str
    source_timestamp: datetime | None
    verified_at: datetime
    geography: str
    explanation: str
    official_alert: FeedAlert | None = None
    evidence_id: str | None = None
    kind: ClaimKind | None = None


class Guidance(StrictModel):
    text: str
    source: str
    url: str
    action_id: str = ""
    group: Literal["immediate", "when_safe", "avoid", "communicate", "secondary"] = "immediate"
    hazard_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    conditions: str | None = None


class Hazard(StrictModel):
    id: str
    category: Category
    subtype: str
    priority: PriorityLevel
    status: Literal["reported", "inferred"]
    evidence_ids: list[str]
    exposure: list[str]
    escalations: list[str]
    uncertainty: str
    needs: list[Need]


class IncidentEvent(StrictModel):
    version: int
    timestamp: datetime
    kind: Literal["Initial report", "Clarification", "Additional evidence", "Correction"]
    priority: PriorityLevel
    hazards: list[Category]
    verification: FeedState | Literal["synthetic"]


class FollowUp(StrictModel):
    id: QuestionID
    prompt: Short
    options: list[str]


class Answer(StrictModel):
    question: QuestionID
    answer: Short


class Result(StrictModel):
    id: str
    schema_version: Literal["1"] = "1"
    mode: Literal["incident", "forward", "simulation"]
    state: Literal["READY", "REVIEW_REQUIRED", "NEEDS_RETRY"]
    version: int
    created_at: datetime
    analysis_status: Literal["gemini", "local_fallback", "unavailable", "synthetic"]
    gemini_issue: GeminiIssue | None = None
    model: str | None
    category: Category
    summary: str
    language: str | None
    location: str | None
    people_affected: int | None
    needs: list[Need]
    priority: Literal["P0", "P1", "P2", "P3", "UNKNOWN"]
    priority_reason: str
    evidence: list[Evidence]
    conflicts: list[tuple[str, str]]
    missing: list[str]
    questions: list[str]
    observations: list[str]
    policy_version: str
    checklist: list[Guidance]
    feed_state: FeedState | Literal["synthetic"]
    feed_checked_at: datetime | None = None
    warnings: list[FeedAlert]
    next_question: FollowUp | None = None
    answers: list[Answer] = Field(default_factory=list)
    danger_known: bool = False
    hazards: list[Hazard] = Field(default_factory=list)
    intent: Intent | None = None
    answer_now: str | None = None
    people_count_basis: str | None = None
    timeline: list[IncidentEvent] = Field(default_factory=list)
    feed_issue: str | None = None


class ActionPacket(StrictModel):
    label: str
    incident_id: str
    category: Category
    priority: str
    timestamp: datetime
    evidence_counts: dict[str, int]
    guidance: list[str]
    official_links: list[str]
    risk_basis: str = ""
    missing_count: int = 0
    verification: FeedState | Literal["synthetic"] = "not_applicable"
    hazards: list[Category] = Field(default_factory=list)
    note: str
