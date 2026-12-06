from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class ErrorDetail(StrictModel):
    code: str
    message: str


class ErrorResponse(StrictModel):
    error: ErrorDetail


class DemoJobInput(StrictModel):
    steps: int = Field(default=12, ge=1, le=20)
    delay_ms: int = Field(default=250, ge=100, le=1000)


class JobView(StrictModel):
    id: str
    kind: str
    state: Literal["queued", "running", "waiting_review", "waiting_quota", "completed", "failed", "cancelled"]
    payload: dict
    result: dict | None
    progress: int
    attempts: int
    max_attempts: int
    cancel_requested: bool
    next_attempt_at: float
    last_error: str | None
    created_at: float
    updated_at: float


class EventView(StrictModel):
    id: int
    job_id: str
    kind: str
    data: dict
    created_at: float


class ProviderState(StrictModel):
    status: Literal["installed_unverified", "blocked", "degraded"]
    reason: str
    installed_models: list[str] = Field(default_factory=list)


class Readiness(StrictModel):
    status: Literal["ready", "degraded", "blocked"]
    database: str
    worker: str
    providers: dict[str, ProviderState]
    model_inference_implemented: bool = True
    dev_jobs_enabled: bool


# DTOs for later phases: no unauthenticated business endpoints are exposed yet.
class UserView(StrictModel):
    id: UUID
    email: str
    display_name: str
    active: bool


class SessionView(StrictModel):
    user: UserView
    expires_at: float


class CompanyProfileInput(StrictModel):
    shared_fields: dict = Field(default_factory=dict)
    private_fields: dict = Field(default_factory=dict)


class CompanyProfileView(CompanyProfileInput):
    id: UUID
    organization_id: UUID
    version: int = Field(ge=1)


class OrganizationCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    industry: str = Field(min_length=1, max_length=80)
    cloud_allowed: bool = False


class ContractCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=80)
    party_a: UUID
    party_b: UUID

    @model_validator(mode="after")
    def distinct_parties(self):
        if self.party_a == self.party_b:
            raise ValueError("Contract parties must be distinct organizations")
        return self


class VersionRef(StrictModel):
    id: UUID
    version: int = Field(ge=1)
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class SourceRef(StrictModel):
    document_version_id: UUID
    chunk_id: UUID
    location: dict


class DocumentVersionView(StrictModel):
    id: UUID
    document_id: UUID
    version: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    media_type: str
    byte_count: int = Field(ge=0)
    parse_state: str


class ReviewDecisionInput(StrictModel):
    finding_id: UUID
    contract_version_id: UUID
    action: Literal["accept", "reject", "request_revision"]
    rationale: str = Field(min_length=1, max_length=4000)


class FindingView(StrictModel):
    id: UUID
    classification: Literal["aligned", "conflicting", "missing", "unclear", "not_applicable"]
    explanation: str
    sources: list[SourceRef]


class ApprovalInput(StrictModel):
    request_id: UUID
    expected_content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class ModelRunView(StrictModel):
    id: UUID
    role: str
    provider: str
    requested_model: str
    actual_model: str | None
    validation: dict
    timing: dict
    error_code: str | None
