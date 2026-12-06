"""Offsets address normalized extracted text, never bytes inside PDF/DOCX files."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvidenceError(ValueError):
    """An invalid input or unresolvable evidence reference."""


class SourceLocation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["text", "pdf_page", "docx_paragraph", "docx_table_cell", "reference"]
    page: int | None = None
    paragraph: int | None = None
    table: int | None = None
    row: int | None = None
    column: int | None = None
    section: str | None = None


class EvidenceSpan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str
    version_id: str
    chunk_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str = Field(min_length=1)
    location: SourceLocation

    @model_validator(mode="after")
    def check_span(self):
        if self.end <= self.start or self.end - self.start != len(self.text):
            raise ValueError("Evidence offsets must exactly describe the stored text")
        return self


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_id: str
    source_id: str
    chunk_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1)


class IngestionResult(BaseModel):
    document_id: str
    version_id: str
    parent_version_id: str | None
    filename: str
    doc_type: str
    content_sha256: str
    chunks_indexed: int
    duplicate: bool
    status: Literal["INDEXED"] = "INDEXED"
    warnings: list[str] = Field(default_factory=list)


class DocumentVersion(BaseModel):
    document_id: str
    version_id: str
    parent_version_id: str | None
    filename: str
    doc_type: str
    content_sha256: str
    created_at: str
    extraction_profile: str
    normalized_text: str
    spans: list[EvidenceSpan]
    warnings: list[str] = Field(default_factory=list)
