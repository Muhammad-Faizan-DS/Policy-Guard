from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    @field_validator("password", mode="before")
    @classmethod
    def preserve_password(cls, value):
        return value
    model_config = ConfigDict(extra="forbid")


class OrganizationCreate(Input):
    slug: str = Field(min_length=3, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=200)
    industry: str = Field(min_length=2, max_length=80)


class SharedProfile(Input):
    legal_name: str = Field(default="", max_length=200)
    jurisdiction: str = Field(default="", max_length=150)
    registration_id: str = Field(default="", max_length=100)
    head_name: str = Field(default="", max_length=200)
    official_email: str = Field(default="", max_length=254)
    official_phone: str = Field(default="", max_length=60)
    official_address: str = Field(default="", max_length=1000)


class PrivateProfile(Input):
    internal_notes: str = Field(default="", max_length=3000)


class ProfileUpdate(Input):
    expected_version: int = Field(ge=1)
    shared: SharedProfile
    private: PrivateProfile = Field(default_factory=PrivateProfile)


class EmployeeShared(Input):
    official_email: str = Field(default="", max_length=254)
    official_phone: str = Field(default="", max_length=60)


class EmployeePrivate(Input):
    residential_address: str = Field(default="", max_length=1000)
    personal_phone: str = Field(default="", max_length=60)
    internal_notes: str = Field(default="", max_length=3000)


class EmployeeInput(Input):
    name: str = Field(min_length=1, max_length=200)
    job_title: str = Field(min_length=1, max_length=100)
    user_id: UUID | None = None
    office_id: UUID | None = None
    shared: EmployeeShared = Field(default_factory=EmployeeShared)
    private: EmployeePrivate = Field(default_factory=EmployeePrivate)


class OfficeInput(Input):
    label: str = Field(min_length=1, max_length=100)
    official_address: str = Field(min_length=1, max_length=1000)


class MembershipInput(Input):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    display_name: str = Field(min_length=1, max_length=200)
    initial_password: str | None = Field(default=None, min_length=12, max_length=256)
    role: Literal["org_admin", "reviewer", "viewer"]


class MembershipChange(Input):
    role: Literal["org_admin", "reviewer", "viewer"]
    active: bool


class ContractInput(Input):
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    project_site: str = Field(default="", max_length=1000)
    organization_id: UUID
    counterparty_slug: str = Field(min_length=3, max_length=100)


class AssignmentInput(Input):
    user_id: UUID
    role: Literal["reviewer", "viewer", "approver", "escalation"]


class CloudPermission(Input):
    allowed: bool
