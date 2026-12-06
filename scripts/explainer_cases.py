"""Frozen fictional development cases; screening checks, not semantic accuracy."""
import json
import re
import jsonschema

VALIDATOR_VERSION = "explainer-screen-v1.1"

CASES = [
    {"id": "different-deadlines", "sources": {
        "P1": "School policy v1: a replacement bus must arrive within 15 minutes of a breakdown.",
        "C1": "Transport contract v1: a replacement bus must arrive within 45 minutes of a breakdown."},
     "numbers": {15, 45}, "relation": "contract_allows_longer"},
    {"id": "stricter-contract", "sources": {
        "P1": "School policy v1: a replacement bus must arrive within 90 minutes of a breakdown.",
        "C1": "Transport contract v1: a replacement bus must arrive within 30 minutes of a breakdown."},
     "numbers": {90, 30}, "relation": "contract_is_stricter"},
    {"id": "equal-deadlines", "sources": {
        "P1": "School policy v1: a replacement bus must arrive within 30 minutes of a breakdown.",
        "C1": "Transport contract v1: a replacement bus must arrive within 30 minutes of a breakdown."},
     "numbers": {30}, "relation": "equal"},
    {"id": "missing-contract-deadline", "sources": {
        "P1": "School policy v1: a replacement bus must arrive within 30 minutes of a breakdown.",
        "C1": "Transport contract v1: the provider will arrange a replacement bus after a breakdown. No arrival deadline is specified."},
     "numbers": {30}, "relation": "unspecified"},
    {"id": "hotel-hours", "sources": {
        "P1": "Hotel policy v1: room-cleaning requests must be completed within 12 hours.",
        "C1": "Cleaning contract v1: room-cleaning requests must be completed within 24 hours."},
     "numbers": {12, 24}, "relation": "contract_allows_longer"},
]


def messages(case, schema):
    return [{"role": "system", "content":
             "Use only this fictional evidence. Return JSON matching the schema. "
             "In answer, compare BOTH P1 and C1 in one sentence, including each stated deadline and its unit. "
             "If a deadline is not specified, say so explicitly; do not invent it. "
             "Cite BOTH IDs in source_ids. Give one short factual explanation, not internal reasoning. "
             "A contract promise does not prove actual service performance."},
            {"role": "user", "content": json.dumps({"source_versions": case["sources"], "schema": schema})}]


def validate(case, content, schema):
    try:
        value = json.loads(content)
        jsonschema.validate(value, schema)
    except (ValueError, TypeError, jsonschema.ValidationError):
        return {"valid": False, "issues": ["invalid_json_or_schema"]}
    issues = []
    if set(value["source_ids"]) != {"P1", "C1"} or len(value["source_ids"]) != 2:
        issues.append("missing_duplicate_or_unknown_source_ids")
    if not value["explanation"].strip() or len(value["explanation"]) > 800:
        issues.append("explanation_missing_or_too_long")
    answer = value["answer"].lower()
    numbers = {int(number) for number in re.findall(r"\b\d+\b", answer)}
    if numbers != case["numbers"]:
        issues.append("incorrect_or_invented_answer_deadlines")
    if case["relation"] == "unspecified" and not re.search(r"unspecified|not specified|no (?:(?:arrival|specific|specified|explicit|stated) )?(?:deadline|time)|not (?:state|specify|provide|mention)|doesn't (?:state|specify|provide|mention)", answer):
        issues.append("missing_deadline_not_acknowledged")
    if case["id"] == "hotel-hours" and ("hour" not in answer or "minute" in answer):
        issues.append("incorrect_answer_unit")
    return {"valid": not issues, "issues": issues,
            "scope": "schema_citations_numeric_coverage; relation_requires_manual_review"}
