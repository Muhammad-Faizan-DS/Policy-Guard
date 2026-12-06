"""Read-only, source-backed clock definitions for an exact version."""
import re
from uuid import UUID

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from . import security
from .audits import bundle
from .models import SourceSection

router = APIRouter(prefix="/api/v1/versions")

ARRIVAL = r"(?:a|the) replacement bus (?:must|shall|will) arrive"
DURATION = r"within (?P<amount>[0-9]{1,5}) (?P<unit>minute|hour)s?"
CLOCK = re.compile(rf"{ARRIVAL} {DURATION} (?:of|after|following) (?P<trigger>.+)")
PROMPT = re.compile(rf"{ARRIVAL} promptly (?:after|following) (?P<trigger>.+)")
TRIGGERS = {
    "a breakdown": "breakdown", "the breakdown": "breakdown", "breakdown": "breakdown",
    "the provider being notified": "notification", "the provider is notified": "notification",
    "the provider was notified": "notification", "notification to the provider": "notification",
}
QUALIFIER = re.compile(r"\b(unless|except(?:ion)?|provided that|subject to|only if|if|excluding|notwithstanding|however)\b")


def interpret(passages):
    """Only recognize a complete unconditional obligation. Keep all context for inspection."""
    definition = {"start": None, "end": None, "minutes": None, "issue": None}
    sentences = []
    for passage in passages:
        text = " ".join(passage["text"].casefold().split())
        text = re.sub(r"^(?:school policy|transport contract|policy|contract):\s*", "", text)
        sentences.extend(s.strip().rstrip(".") for s in re.split(r"(?<=[.!?])\s+", text) if s.strip())
    if not sentences:
        return {**definition, "issue": "No extracted clause is available in this source."}
    if any(QUALIFIER.search(s) for s in sentences):
        return {**definition, "issue": "The source contains a condition or exception. Its applicability must be established first."}
    rules = []
    for text in sentences:
        match = CLOCK.fullmatch(text)
        if not match:
            prompt = PROMPT.fullmatch(text)
            if prompt and len(sentences) == 1:
                return {**definition, "start": TRIGGERS.get(prompt["trigger"]), "end": "arrival",
                        "issue": "The wording says promptly. It does not establish a supported numeric deadline in minutes or hours."}
            if len(sentences) > 1:
                issue = "Additional wording could affect the deadline or its scope. Inspect the cited sections."
            elif not re.search(r"\b[0-9]+\s+(?:minutes?|hours?)\b", text):
                issue = "The wording does not establish a supported numeric deadline in minutes or hours."
            elif not re.match(ARRIVAL + r"\b", text):
                issue = "The wording does not establish a supported mandatory replacement-bus arrival event."
            else:
                issue = "The deadline or its start event is missing or uses unsupported wording."
            return {**definition, "issue": issue}
        start = TRIGGERS.get(match["trigger"])
        minutes = int(match["amount"]) * (60 if match["unit"] == "hour" else 1)
        if start is None:
            partial = {"minutes":minutes, "end":"arrival"} if len(sentences) == 1 else {}
            return {**definition, **partial, "issue": "The start event is unclear. The source must specify breakdown or notification to the provider."}
        rules.append((start, minutes))
    if len(set(rules)) != 1:
        return {**definition, "issue": "This source has competing deadlines or triggers. Their applicable scope is unclear."}
    start, minutes = rules[0]
    return {"start": start, "end": "arrival", "minutes": minutes, "issue": None}


def source_clocks(passages):
    """Separate complete obligations with different triggers and retain their citations."""
    combined = interpret(passages)
    if len(passages) == 1 and not combined["issue"]:
        return [{"passages": passages, **combined}]
    clocks = {}
    for passage in passages:
        for sentence in re.split(r"(?<=[.!?])\s+", passage["text"].strip()):
            if not sentence:
                continue
            cited = {**passage, "text": sentence}
            rule = interpret([cited])
            if rule["issue"]:
                # An exception in a separate section could qualify another clock.
                return [{"passages": passages, **combined}]
            trigger = rule["start"]
            if trigger in clocks and clocks[trigger]["minutes"] != rule["minutes"]:
                return [{"passages": passages, **combined}]
            clocks.setdefault(trigger, {**rule, "passages": []})["passages"].append(cited)
    return list(clocks.values()) or [{"passages": passages, **combined}]


@router.get("/{version_id}/scenario-rules")
def scenario_rules(version_id: UUID, request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    with security.access(request) as (session, user, _):
        version, documents = bundle(session, user.id, str(version_id), settings=request.app.state.settings)
        rules = []
        for doc, source in documents:
            if doc.kind not in {"contract", "policy"}:
                continue
            sections = session.scalars(select(SourceSection).where(
                SourceSection.document_version_id == source.id).order_by(SourceSection.ordinal))
            passages = [{"section": s.ordinal + 1, "text": s.text, "location": s.location} for s in sections]
            for clock in source_clocks(passages):
                rules.append({"kind": doc.kind, "source_id": source.id, "filename": source.filename,
                              "source_version": source.version, **clock})
        return {"version_id": version.id, "version": version.version,
                "rules": sorted(rules, key=lambda r: (r["kind"] != "policy", r["filename"], r["source_id"]))}
