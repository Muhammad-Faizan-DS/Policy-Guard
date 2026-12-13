"""Fixed, explainable rules. The AI model never decides who is at risk."""
from dataclasses import dataclass, field
from datetime import date, timedelta

from .config import EMAIL, Rules


@dataclass
class Student:
    student_id: str
    name: str
    email: str
    attendance: float | None
    cgpa: float | None
    behaviour: list | None
    raw_issues: list[str] = field(default_factory=list)

    @property
    def first_name(self):
        return self.name.split()[0] if self.name.split() else self.name


@dataclass
class Outcome:
    level: str | None
    figures: dict
    issue: str | None = None


def _number(value):
    if value is None or value == "":
        return None, "missing"
    if isinstance(value, bool):
        return None, "unclear"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None, "unclear"
    if number != number:  # NaN
        return None, "unclear"
    return number, None


def read_student(raw: dict) -> tuple[Student | None, list[str]]:
    """Normalise one portal record. Returns (None, issues) when it cannot be identified."""
    if not isinstance(raw, dict):
        return None, ["record_unreadable"]
    student_id = str(raw.get("student_id") or "").strip()
    name = " ".join(str(raw.get("name") or "").split())
    if not student_id or not name or len(student_id) > 64 or len(name) > 200:
        return None, ["student_identity_missing"]
    issues = []
    email = str(raw.get("email") or "").strip().lower()
    if not email:
        issues.append("email_missing")
    elif len(email) > 254 or not EMAIL.match(email):
        issues.append("email_unclear")
        email = ""
    attendance, problem = _number(raw.get("attendance"))
    if problem:
        issues.append("attendance_" + problem)
    cgpa, problem = _number(raw.get("cgpa"))
    if problem:
        issues.append("cgpa_" + problem)
    behaviour = raw.get("behaviour")
    if behaviour is None:
        issues.append("behaviour_missing")
    elif not isinstance(behaviour, list):
        issues.append("behaviour_unclear")
        behaviour = None
    return Student(student_id, name, email, attendance, cgpa, behaviour, issues), issues


def _level(value, high_below, medium_below):
    return "high" if value < high_below else "medium" if value < medium_below else "low"


def fmt(number):
    return f"{number:.2f}".rstrip("0").rstrip(".")


def classify(student: Student, reason: str, rules: Rules, today: date) -> Outcome:
    if reason == "attendance":
        rule = rules.attendance
        value = student.attendance
        if value is None:
            return Outcome(None, {}, "attendance_missing" if "attendance_missing" in student.raw_issues else "attendance_unclear")
        if not 0 <= value <= 100:
            return Outcome(None, {}, "attendance_out_of_range")
        figures = {"attendance": value, "attendance_required": rule.minimum}
        return Outcome(_level(value, rule.high_below, rule.medium_below) if value < rule.minimum else None, figures)
    if reason == "cgpa":
        rule = rules.cgpa
        value = student.cgpa
        if value is None:
            return Outcome(None, {}, "cgpa_missing" if "cgpa_missing" in student.raw_issues else "cgpa_unclear")
        if not 0 <= value <= rule.scale_max:
            return Outcome(None, {}, "cgpa_out_of_range")
        figures = {"cgpa": value, "cgpa_required": rule.minimum}
        return Outcome(_level(value, rule.high_below, rule.medium_below) if value < rule.minimum else None, figures)
    if reason == "behaviour":
        rule = rules.behaviour
        if student.behaviour is None:
            return Outcome(None, {}, "behaviour_missing" if "behaviour_missing" in student.raw_issues else "behaviour_unclear")
        since = today - timedelta(days=rule.lookback_days)
        recent = []
        for item in student.behaviour:
            if not isinstance(item, dict):
                return Outcome(None, {}, "behaviour_unclear")
            severity = str(item.get("severity", "")).lower()
            try:
                when = date.fromisoformat(str(item.get("date", "")))
            except ValueError:
                return Outcome(None, {}, "behaviour_unclear")
            if severity not in {"minor", "major"} or when > today:
                return Outcome(None, {}, "behaviour_unclear")
            if when >= since:
                recent.append({"date": when.isoformat(), "severity": severity,
                               "category": " ".join(str(item.get("category") or "conduct concern").split())[:80]})
        recent.sort(key=lambda x: x["date"])
        count = len(recent)
        major = any(x["severity"] == "major" for x in recent)
        level = None
        if (major and rule.major_is_high) or count >= rule.high_incidents:
            level = "high"
        elif count >= rule.medium_incidents:
            level = "medium"
        elif count >= rule.low_incidents:
            level = "low"
        latest = recent[-1] if recent else None
        figures = {"incident_count": count, "lookback_days": rule.lookback_days, "incidents": recent,
                   "latest_incident": f"{latest['date']} ({latest['category']})" if latest else ""}
        return Outcome(level, figures)
    raise ValueError("unknown reason")


def template_values(student: Student, reason: str, level: str, figures: dict, rules: Rules, guidance: str, sender_name: str):
    """Only this student's own figures. Missing values render as an empty string."""
    values = {"name": student.name, "first_name": student.first_name, "student_id": student.student_id,
              "level": rules.level_names[level], "guidance": guidance, "sender_name": sender_name,
              "attendance": "", "attendance_required": "", "cgpa": "", "cgpa_required": "",
              "incident_count": "", "latest_incident": ""}
    if reason == "attendance":
        values.update(attendance=fmt(figures["attendance"]) + "%", attendance_required=fmt(figures["attendance_required"]) + "%")
    elif reason == "cgpa":
        values.update(cgpa=fmt(figures["cgpa"]), cgpa_required=fmt(figures["cgpa_required"]))
    else:
        values.update(incident_count=str(figures["incident_count"]), latest_incident=figures["latest_incident"])
    return values
