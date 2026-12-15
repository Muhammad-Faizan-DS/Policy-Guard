"""Read-only test portal, deterministic rules and local correspondence."""

import json
import re
from collections import Counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

REASONS = ("Attendance", "CGPA", "Behaviour")
LEVELS = ("High", "Medium", "Low")
ADDRESS = r"^[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*@example\.test$"


class Rule(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )
    high: float
    medium: float
    limit: float
    sender: str = Field(pattern=ADDRESS, max_length=100)
    template: str = Field(min_length=10, max_length=500)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rules: dict[str, Rule]
    days: int = Field(default=7, ge=1, le=365)
    schedule: str = Field(default="", pattern=r"^$|^(?:[01]\d|2[0-3]):[0-5]\d$")
    automatic: bool = False
    trigger: Literal["new", "weekly", "threshold"] = "new"
    weekday: int = Field(default=0, ge=0, le=6)
    minimums: dict[str, Literal["Off", "High", "Medium", "Low"]] = Field(
        default_factory=lambda: dict.fromkeys(REASONS, "High")
    )
    ollama: bool = False
    model: str = Field(default="llama3.2:3b", pattern=r"^[\w.:-]{1,80}$")
    reviewer: str = Field(default="madam@example.test", pattern=ADDRESS)
    simulate: str = Field(
        default="None", pattern="^(None|Login failure|Read failure|Missing value)$"
    )

    @model_validator(mode="after")
    def check_rules(self):
        if set(self.minimums) != set(REASONS):
            raise ValueError("Choose a minimum level for each reason.")
        if self.automatic and self.trigger != "new" and not self.schedule:
            raise ValueError("Set a daily check time for automatic delivery.")
        if (
            self.automatic
            and self.trigger == "threshold"
            and set(self.minimums.values()) == {"Off"}
        ):
            raise ValueError("Enable at least one reason for automatic delivery.")
        if set(self.rules) != set(REASONS):
            raise ValueError("Configure all three reasons.")
        for reason, r in self.rules.items():
            private_copy(r.template)
            if reason == "Behaviour":
                if not (
                    1 <= r.limit < r.medium < r.high <= 100
                    and all(x.is_integer() for x in (r.high, r.medium, r.limit))
                ):
                    raise ValueError(
                        "Incident counts must be increasing whole numbers from 1 to 100."
                    )
            elif (
                not 0 <= r.high < r.medium < r.limit <= (4 if reason == "CGPA" else 100)
            ):
                raise ValueError(f"Check the {reason} boundaries and scale.")
        if len({r.sender.lower() for r in self.rules.values()}) != 3:
            raise ValueError("Use a separate sender for each reason.")
        return self


class PortalError(Exception):
    pass


class DemoPortal:
    """Each authorised role gets a fresh, read-only class snapshot."""

    def read(self, reason, account, simulate):
        if not re.fullmatch(ADDRESS, account) or simulate == "Login failure":
            raise PortalError(
                f"{reason} account login failed. Check the account and rerun."
            )
        if simulate == "Read failure" and reason == "Behaviour":
            raise PortalError(
                "Behaviour records could not be read. Check access and rerun."
            )
        rows = demo_records()
        if simulate == "Missing value":
            rows[0]["Attendance"] = None
        return rows


def demo_records():
    people = [
        ("Ayesha Khan", 54, 3.2, 0),
        ("Hamza Ali", 88, 1.42, 0),
        ("Zara Ahmed", 91, 3.1, 3),
        ("Bilal Hassan", 65, 2.5, 0),
        ("Fatima Noor", 84, 1.67, 0),
        ("Omar Malik", 89, 2.7, 2),
        ("Sara Iqbal", 68, 1.93, 0),
        ("Hassan Raza", 73, 3, 0),
        ("Mariam Sheikh", 85, 1.86, 0),
        ("Daniyal Shah", 83, 3, 1),
        ("Eman Tariq", 72, 3.2, 1),
    ]
    for first in ["Anaya", "Ahmed", "Zain", "Hira", "Maryam", "Rayan", "Nasir"]:
        for last in ["Aziz", "Saeed", "Aslam", "Akram", "Farooq", "Saif", "Nadeem"]:
            people.append(
                (
                    first + " " + last,
                    75 + len(people) % 24,
                    2 + len(people) % 21 / 10,
                    0,
                )
            )
    rows = [
        {
            "name": n,
            "sid": f"SSA-{24001 + i}",
            "email": f"s{24001 + i}@example.test",
            "Attendance": a,
            "CGPA": g,
            "Behaviour": b,
        }
        for i, (n, a, g, b) in enumerate(people)
    ]
    return rows


def private_copy(text, sid=None):
    normalized = " ".join(text.casefold().split())
    for student in demo_records():
        if student["sid"] == sid:
            continue
        if any(
            student[field].casefold() in normalized
            for field in ("name", "email", "sid")
        ):
            raise ValueError("Remove identifying details belonging to another student.")


def collect(portal, settings):
    rows = None
    for reason in REASONS:
        data = portal.read(reason, settings.rules[reason].sender, settings.simulate)
        if len(data) != 60 or (rows is not None and rows != data):
            raise PortalError(
                "Incomplete or inconsistent class records. All outreach stopped."
            )
        rows = data
    return rows


def validate(rows):
    ids = Counter(row.get("sid") for row in rows)
    emails = Counter(str(row.get("email")).lower() for row in rows)
    for i, row in enumerate(rows, 1):
        invalid = []
        sid, email = row.get("sid"), row.get("email")
        if not re.fullmatch(r"SSA-\d+", sid or "") or ids[sid] > 1:
            invalid.append("student ID")
        if not re.fullmatch(ADDRESS, email or "") or emails[email.lower()] > 1:
            invalid.append("email")
        if not re.fullmatch(r"[A-Za-z]+(?:[ '-][A-Za-z]+)+", row.get("name") or ""):
            invalid.append("name")
        for key, maximum in zip(REASONS, (100, 4, 100)):
            x = row.get(key)
            if (
                type(x) not in (int, float)
                or not 0 <= x <= maximum
                or (key == "Behaviour" and type(x) != int)
            ):
                invalid.append(key)
        yield (
            row,
            f"Record {i} ({sid or 'ID missing'}) skipped. Missing or unclear: {', '.join(invalid)}."
            if invalid
            else "",
        )


def classify(reason, value, rule):
    thresholds = (rule.high, rule.medium, rule.limit)
    for level, threshold in zip(LEVELS, thresholds):
        if value >= threshold if reason == "Behaviour" else value < threshold:
            return level


def facts(reason, value, rule):
    if reason == "Behaviour":
        figure = f"{value} incident{'s' if value != 1 else ''}"
        return figure, f"Your record shows {figure} of concern about classroom conduct."
    suffix = "%" if reason == "Attendance" else ""
    figure = f"{value:g}{suffix}"
    return (
        figure,
        f"Your current {reason if reason == 'CGPA' else 'attendance'} is {figure}. The required minimum is {rule.limit:g}{suffix}.",
    )


DEFAULT = Settings(
    rules={
        "Attendance": Rule(
            high=60,
            medium=70,
            limit=75,
            sender="attendance@example.test",
            template="Please meet your attendance adviser this week to plan how to attend upcoming classes.",
        ),
        "CGPA": Rule(
            high=1.5,
            medium=1.8,
            limit=2,
            sender="cgpa@example.test",
            template="Please book a meeting with your academic adviser this week. Free tutoring is available.",
        ),
        "Behaviour": Rule(
            high=3,
            medium=2,
            limit=1,
            sender="behaviour@example.test",
            template="Please follow classroom conduct guidelines and meet your student adviser this week to discuss these concerns.",
        ),
    }
)


def opening(settings, reason):
    """Let a local model compose a letter with mandatory, server-filled slots."""
    choices = {
        "greeting": ["Dear", "Hello"],
        "intro": [
            "I’m reaching out to offer support.",
            "We’re here to help you get back on track.",
            "I’d like to work with you on a plan for the weeks ahead.",
        ],
        "support": [
            "",
            "We can discuss any barriers together.",
            "You are welcome to ask for help.",
        ],
        "closing": ["Best wishes", "Kind regards", "With best wishes"],
    }
    if not settings.ollama:
        return {k: v[0] for k, v in choices.items()}
    schema = {
        "type": "object",
        "required": list(choices),
        "additionalProperties": False,
        "properties": {k: {"type": "string", "enum": v} for k, v in choices.items()},
    }
    with httpx.Client(
        base_url="http://127.0.0.1:11434", trust_env=False, timeout=12
    ) as client:
        response = client.post(
            "/api/generate",
            json={
                "model": settings.model,
                "stream": False,
                "prompt": f"Compose a short respectful student {reason} email as JSON. Choose a greeting, introduction, supportive sentence and closing from this schema. The system inserts the private figures and action. {json.dumps(schema)}",
                "format": schema,
                "options": {"num_predict": 160},
            },
        )
        response.raise_for_status()
        letter = json.loads(response.json()["response"])
        if (
            not isinstance(letter, dict)
            or set(letter) != set(choices)
            or any(letter[k] not in v for k, v in choices.items())
        ):
            raise ValueError("Unapproved wording")
        return letter


def render(letter, name, reason, fact, template):
    action = (template + " " + letter["support"]).strip()
    return (
        f"{letter['greeting']} {name},\n\n{letter['intro']} {fact}\n\n"
        f"{action}\n\n{letter['closing']},\n{reason} team"
    )
