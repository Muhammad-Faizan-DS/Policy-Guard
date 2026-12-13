"""Validated, versioned settings for the At-Risk Students agent.

Every default marked "to confirm" comes from the open questions for Madam in the
requirements. Passwords are never stored here: they are read from environment
variables (see ``secret_name``) so they stay out of the database and repository.
"""
from string import Formatter
from typing import Literal
import os
import re

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..model_adapters import LOCAL_MODELS
from ..settings import ROOT
from . import REASONS

Reason = Literal["behaviour", "attendance", "cgpa"]
EMAIL = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]+$")
PLACEHOLDERS = {
    "name", "first_name", "student_id", "level", "attendance", "attendance_required", "cgpa",
    "cgpa_required", "incident_count", "latest_incident", "guidance", "sender_name",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def valid_email(value: str, *, optional: bool = True) -> str:
    value = value.strip()
    if not value and optional:
        return value
    if len(value) > 254 or not EMAIL.match(value):
        raise ValueError("invalid email address")
    return value.lower()


class AttendanceRule(Strict):
    # To confirm with Madam: minimum percentage and level bands.
    minimum: float = Field(default=75.0, ge=0, le=100)
    high_below: float = Field(default=60.0, ge=0, le=100)
    medium_below: float = Field(default=70.0, ge=0, le=100)

    @model_validator(mode="after")
    def ordered(self):
        if not self.high_below <= self.medium_below <= self.minimum:
            raise ValueError("attendance bands must satisfy high <= medium <= minimum")
        return self


class CgpaRule(Strict):
    # To confirm with Madam: minimum CGPA and level bands.
    scale_max: float = Field(default=4.0, gt=0, le=10)
    minimum: float = Field(default=2.0, ge=0, le=10)
    high_below: float = Field(default=1.5, ge=0, le=10)
    medium_below: float = Field(default=1.75, ge=0, le=10)

    @model_validator(mode="after")
    def ordered(self):
        if not self.high_below <= self.medium_below <= self.minimum <= self.scale_max:
            raise ValueError("CGPA bands must satisfy high <= medium <= minimum <= scale")
        return self


class BehaviourRule(Strict):
    # To confirm with Madam: what on the portal counts as a behaviour problem.
    lookback_days: int = Field(default=120, ge=1, le=730)
    low_incidents: int = Field(default=1, ge=1, le=50)
    medium_incidents: int = Field(default=2, ge=1, le=50)
    high_incidents: int = Field(default=3, ge=1, le=50)
    major_is_high: bool = True

    @model_validator(mode="after")
    def ordered(self):
        if not self.low_incidents <= self.medium_incidents <= self.high_incidents:
            raise ValueError("behaviour incident counts must satisfy low <= medium <= high")
        return self


class Rules(Strict):
    attendance: AttendanceRule = AttendanceRule()
    cgpa: CgpaRule = CgpaRule()
    behaviour: BehaviourRule = BehaviourRule()
    # To confirm with Madam: the name of the third level.
    level_names: dict[Literal["high", "medium", "low"], str] = {"high": "High", "medium": "Medium", "low": "Low"}

    @field_validator("level_names")
    @classmethod
    def names(cls, value):
        if set(value) != {"high", "medium", "low"} or any(not 1 <= len(v.strip()) <= 30 for v in value.values()):
            raise ValueError("three level names of 1-30 characters are required")
        return {k: v.strip() for k, v in value.items()}


class Account(Strict):
    label: str = Field(min_length=1, max_length=100)
    sender_name: str = Field(min_length=1, max_length=100)
    sender_email: str = ""
    portal_username: str = Field(default="", max_length=200)
    smtp_host: str = Field(default="", max_length=200)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = Field(default="", max_length=200)
    smtp_starttls: bool = True

    @field_validator("sender_email")
    @classmethod
    def email(cls, value):
        return valid_email(value)

    @field_validator("smtp_host")
    @classmethod
    def host(cls, value):
        value = value.strip()
        if value and not re.fullmatch(r"[A-Za-z0-9.-]+", value):
            raise ValueError("invalid SMTP host")
        return value


class Template(Strict):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def placeholders(self):
        for text in (self.subject, self.body):
            try:
                fields = {name for _, name, _, _ in Formatter().parse(text) if name is not None}
            except ValueError:
                raise ValueError("template has unbalanced braces") from None
            unknown = fields - PLACEHOLDERS
            if unknown:
                raise ValueError("unknown template placeholder: " + ", ".join(sorted(unknown)))
        return self


class Schedule(Strict):
    enabled: bool = False
    time: str = "09:00"

    @field_validator("time")
    @classmethod
    def clock(cls, value):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("time must be HH:MM (24-hour)")
        return value


class Delivery(Strict):
    mode: Literal["outbox", "smtp"] = "outbox"
    # While testing, every student email goes here instead of the student's address.
    test_recipient: str = ""

    @field_validator("test_recipient")
    @classmethod
    def email(cls, value):
        return valid_email(value)


class Portal(Strict):
    kind: Literal["fixture", "ssa"] = "fixture"
    base_url: str = Field(default="", max_length=300)
    # Must be set only after the university has given written permission to automate login.
    permission_confirmed: bool = False
    # Test aid for the made-up portal: reasons whose login should fail.
    fixture_login_failures: list[Reason] = []


class Drafting(Strict):
    mode: Literal["ollama", "template"] = "ollama"
    model: str = "qwen2.5:3b"

    @field_validator("model")
    @classmethod
    def local(cls, value):
        if value not in LOCAL_MODELS:
            raise ValueError("model must be an allow-listed local Ollama model")
        return value


DEFAULT_TEMPLATES = {
    "behaviour": {
        "subject": "A conduct concern we would like to discuss",
        "body": (
            "Dear {first_name},\n\n"
            "Our records show {incident_count} recorded conduct concern(s) on your file, most recently: {latest_incident}.\n\n"
            "All students are expected to follow the university code of conduct and to treat staff and fellow "
            "students with respect, both in class and on campus.\n\n"
            "{guidance}\n\n"
            "If you think this record is wrong, please reply to this email so we can check it.\n\n"
            "Kind regards,\n{sender_name}"),
    },
    "attendance": {
        "subject": "Your attendance needs attention",
        "body": (
            "Dear {first_name},\n\n"
            "Our records show that your attendance is currently {attendance}. The required minimum is {attendance_required}.\n\n"
            "{guidance}\n\n"
            "If you think this figure is wrong, please reply to this email so we can check it.\n\n"
            "Kind regards,\n{sender_name}"),
    },
    "cgpa": {
        "subject": "Support for your academic progress",
        "body": (
            "Dear {first_name},\n\n"
            "Your current CGPA is {cgpa}, which is below the required minimum of {cgpa_required}.\n\n"
            "Support is available: {guidance}\n\n"
            "If you think this figure is wrong, please reply to this email so we can check it.\n\n"
            "Kind regards,\n{sender_name}"),
    },
}

DEFAULT_GUIDANCE = {
    "behaviour": "Please meet your class advisor during office hours this week to talk about this.",
    "attendance": "Please attend all remaining classes and meet your class advisor this week to agree a plan to recover your attendance.",
    "cgpa": "You can book a meeting with your class advisor or the academic support centre for study planning and tutoring.",
}

DEFAULT_ACCOUNTS = {
    "behaviour": {"label": "Behaviour account", "sender_name": "Class Advisor (Behaviour)", "sender_email": "behaviour@ssa.example.test"},
    "attendance": {"label": "Attendance account", "sender_name": "Class Advisor (Attendance)", "sender_email": "attendance@ssa.example.test"},
    "cgpa": {"label": "CGPA account", "sender_name": "Class Advisor (Academic)", "sender_email": "cgpa@ssa.example.test"},
}


class AtRiskConfigData(Strict):
    rules: Rules = Rules()
    accounts: dict[Reason, Account] = {k: Account(**v) for k, v in DEFAULT_ACCOUNTS.items()}
    templates: dict[Reason, Template] = {k: Template(**v) for k, v in DEFAULT_TEMPLATES.items()}
    guidance: dict[Reason, str] = dict(DEFAULT_GUIDANCE)
    schedule: Schedule = Schedule()
    delivery: Delivery = Delivery()
    portal: Portal = Portal()
    drafting: Drafting = Drafting()
    # Review mode: nothing is sent until Madam approves. Switch off only once drafts are proven reliable.
    review_required: bool = True
    # To confirm with Madam: days before the same student can be emailed again for the same reason.
    cooldown_days: int = Field(default=7, ge=0, le=365)
    report_recipient: str = ""
    report_account: Reason = "attendance"

    @field_validator("accounts", "templates", "guidance")
    @classmethod
    def every_reason(cls, value):
        if set(value) != set(REASONS):
            raise ValueError("an entry is required for behaviour, attendance and cgpa")
        return value

    @field_validator("guidance")
    @classmethod
    def guidance_text(cls, value):
        if any(not 1 <= len(v.strip()) <= 600 for v in value.values()):
            raise ValueError("guidance must be 1-600 characters")
        return {k: v.strip() for k, v in value.items()}

    @field_validator("report_recipient")
    @classmethod
    def report_email(cls, value):
        return valid_email(value)

    @model_validator(mode="after")
    def portal_permission(self):
        if self.portal.kind == "ssa" and not self.portal.permission_confirmed:
            raise ValueError("confirm the university's permission before using the real portal")
        return self


def secret_name(reason: str, kind: Literal["portal", "smtp"]) -> str:
    return f"PG_AR_{reason.upper()}_{kind.upper()}_PASSWORD"


def read_secret(name: str) -> str:
    """Environment first, then the local gitignored .env file. Never logged or stored."""
    value = os.environ.get(name)
    if value:
        return value
    return dotenv_values(ROOT / ".env", interpolate=False).get(name) or ""


def secret_status():
    return {reason: {kind: bool(read_secret(secret_name(reason, kind))) for kind in ("portal", "smtp")} for reason in REASONS}
