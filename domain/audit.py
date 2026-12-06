"""Strict model outputs and version-bound audit requests."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AuditInput(StrictModel):
    document_version_id: str
    framework_version_id: str
    requirement_ids: list[str] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique_requirements(self):
        if len(set(self.requirement_ids)) != len(self.requirement_ids):
            raise ValueError("Requirement IDs must be unique")
        return self


class Quote(StrictModel):
    handle: str = Field(min_length=1, max_length=12, description="Evidence identifier, such as p1 or r1")
    quote: str = Field(min_length=1, max_length=2400, description="Verbatim words copied from the evidence text, never the handle or a paraphrase")


class Statement(StrictModel):
    text: str = Field(min_length=1, max_length=500)
    evidence: list[Quote] = Field(min_length=1, max_length=3)


class Extraction(StrictModel):
    statements: list[Statement] = Field(max_length=8)


class Finding(StrictModel):
    requirement_id: str
    category: Literal["SUPPORTED", "CONFLICTING", "MISSING", "UNCLEAR"]
    reasoning: str = Field(min_length=1, max_length=800)
    uncertainty: str = Field(max_length=400)
    policy: list[Quote] = Field(max_length=3)
    reference: list[Quote] = Field(min_length=1, max_length=2)
    absence_reason: str = Field(default="", max_length=600)


class Findings(StrictModel):
    findings: list[Finding] = Field(min_length=1, max_length=3)


class Judgment(StrictModel):
    requirement_id: str
    status: Literal["PASSED", "FAILED", "NEEDS_REVIEW"]
    feedback: str = Field(max_length=800)


class Critique(StrictModel):
    judgments: list[Judgment] = Field(min_length=1, max_length=3)


class AuditReview(StrictModel):
    expected_revision: int = Field(ge=1)
    document_version_id: str
    framework_version_id: str
    decision: Literal["acknowledge", "reject"]
    rationale: str = Field(min_length=1, max_length=2000)
