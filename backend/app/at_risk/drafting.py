"""Email drafting. The local Ollama model writes text only; every draft is checked.

A model draft is rejected (and the editable template used instead) unless it
addresses the student by name, quotes the student's own figures, and contains no
number, email address or link that is not part of this student's own facts.
"""
import asyncio
import json
import re

from ..model_adapters import Adapters, ProviderError, Target
from .config import AtRiskConfigData, Template

PROMPT_VERSION = "at-risk-email-v1"
SCHEMA = {"type": "object", "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
          "required": ["subject", "body"], "additionalProperties": False}
NUMBER = re.compile(r"\d+(?:\.\d+)?")
ADDRESS = re.compile(r"[^\s@<>]+@[^\s@<>]+")
LINK = re.compile(r"https?://|www\.", re.I)
UNAVAILABLE = {"provider_unavailable", "provider_timeout", "provider_disconnected", "model_not_allowlisted",
               "provider_request_rejected", "model_completion_capability_missing", "actual_model_mismatch"}
COVERS = {
    "behaviour": "the concern (quote the recorded concern), the expected conduct, and whom to meet",
    "attendance": "the current attendance, the required level, and the next step",
    "cgpa": "the current CGPA, the required level, and the support available",
}


def render(template: Template, values: dict) -> tuple[str, str]:
    subject = " ".join(template.subject.format_map(values).split())[:200]
    return subject, template.body.format_map(values).strip()


def _numbers(text):
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in NUMBER.findall(text)}


def check(subject: str, body: str, reason: str, values: dict, allowed_text: str) -> str | None:
    """Return a rejection code, or None when the draft is safe to show for review."""
    if not 1 <= len(subject) <= 200 or not 40 <= len(body) <= 3000:
        return "length"
    text = subject + "\n" + body
    if values["first_name"].lower() not in body.lower():
        return "student_name_missing"
    required = {"attendance": ["attendance", "attendance_required"], "cgpa": ["cgpa", "cgpa_required"],
                "behaviour": ["incident_count"]}[reason]
    for key in required:
        figure = values[key].rstrip("%")
        if figure not in _numbers(body):
            return "figure_missing:" + key
    if ADDRESS.search(text):
        return "email_address_in_text"
    if LINK.search(text):
        return "link_in_text"
    extra = _numbers(text) - _numbers(allowed_text)
    if extra:
        return "unsupported_number"
    return None


async def _generate(adapters, model, messages):
    target = Target("ollama", model, 2048, 450, keep_alive="10m")
    return await adapters.generate(target, messages, SCHEMA)


class Drafter:
    def __init__(self, settings, config: AtRiskConfigData, adapters=None):
        self.config = config
        self.adapters = adapters or Adapters(settings)
        self.model_disabled = config.drafting.mode != "ollama"
        self.disabled_reason = "template_mode" if self.model_disabled else ""

    def draft(self, reason: str, values: dict) -> dict:
        template = self.config.templates[reason]
        fallback_subject, fallback_body = render(template, values)
        result = {"subject": fallback_subject, "body": fallback_body, "source": "template",
                  "note": self.disabled_reason, "prompt_version": PROMPT_VERSION}
        if self.model_disabled:
            return result
        facts = {k: v for k, v in values.items() if v != ""}
        allowed_text = json.dumps(facts) + template.subject + template.body
        messages = [
            {"role": "system", "content": (
                "You write one short, respectful, plain-text email from a university class advisor to one student. "
                "Use only the facts provided. Never invent figures, dates, names, rules, links or contact details. "
                "Do not mention any other student. Do not threaten. Keep it under 170 words. "
                "Address the student by first name and sign off with the sender name. "
                "Return JSON with keys subject and body.")},
            {"role": "user", "content": json.dumps({
                "reason": reason, "the_email_must_cover": COVERS[reason], "facts": facts,
                "reference_template": {"subject": fallback_subject, "body": fallback_body}}, ensure_ascii=False)},
        ]
        try:
            generation = asyncio.run(_generate(self.adapters, self.config.drafting.model, messages))
            data = json.loads(generation.content)
            subject = " ".join(str(data.get("subject", "")).split())
            body = str(data.get("body", "")).replace("\r\n", "\n").strip()
        except ProviderError as error:
            if error.code in UNAVAILABLE:
                self.model_disabled, self.disabled_reason = True, "model_unavailable:" + error.code
            result["note"] = "model_unavailable:" + error.code
            return result
        except (ValueError, TypeError, AttributeError):
            result["note"] = "model_output_unreadable"
            return result
        problem = check(subject, body, reason, values, allowed_text)
        if problem:
            result["note"] = "model_output_rejected:" + problem
            return result
        return {"subject": subject, "body": body, "source": "ollama", "note": generation.model,
                "prompt_version": PROMPT_VERSION}
