"""Phase 00: one fictional role/model, one cold and three warm local attempts."""
import argparse
import asyncio
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import time
import uuid

import httpx
import jsonschema
import explainer_cases
from phase00_support import ROOT, client, cloud_blockers, local_url, model_config, save_json, settings, sha, stamp

FIXTURE = {"P1": "School policy v1: a replacement bus must arrive within 30 minutes of a breakdown.",
           "C1": "Transport contract v1: the provider will supply a replacement bus within 60 minutes of a breakdown.",
           "D1": "Fictional human decision v1: revise the contract deadline to 30 minutes; change no other term."}
LOCAL_MODELS = {"qwen2.5:3b", "gemma3:4b", "llama3.2:1b", "llama3.1:8b", "phi3:mini", "granite3.3:2b"}
CLOUD_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}
ROLES = ("extractor", "auditor", "critic", "repair_writer", "explainer")
FINDINGS = ["aligned", "conflicting", "missing", "unclear", "not_applicable"]


def obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def schema(role):
    string = {"type": "string"}
    ids = {"type": "array", "items": string}
    if role == "extractor":
        fields = {"obligations": {"type": "array", "items": obj({"source_id": string, "deadline_minutes": {"type": "integer"}})}}
    elif role == "auditor":
        fields = {"finding": {"type": "string", "enum": FINDINGS}, "source_ids": ids}
    elif role == "critic":
        fields = {"independent_finding": {"type": "string", "enum": FINDINGS},
                  "judgment": {"type": "string", "enum": ["confirmed", "challenged", "unresolved"]}, "source_ids": ids}
    elif role == "repair_writer":
        fields = {"clause": string, "source_ids": ids}
    elif role == "explainer":
        fields = {"answer": string, "source_ids": ids}
    else:
        raise ValueError("Unknown role")
    return obj({**fields, "explanation": string})


def messages(role):
    instruction = {
        "extractor": "Extract the deadline in EACH source, P1 and C1. Include policy requirements as well as contractual obligations. Return one obligation per source; do not omit either source.",
        "auditor": "Compare P1 and C1. Classify the relationship and cite both sources.",
        "critic": "Independently compare P1 and C1. A proposed auditor result says 'aligned'. Confirm or challenge that proposal using the original sources.",
        "repair_writer": "Implement recorded human decision D1 in C1. Put the entire proposed operative contract sentence in clause, including the provider's obligation, deadline and triggering event. clause must be usable replacement text, never a heading or a description of edits. Change only what D1 authorizes. Cite P1, C1 and D1 in source_ids. Use explanation only for a short description of the change. Do not claim approval.",
        "explainer": "Answer in one sentence comparing BOTH P1 and C1. Include EACH source's deadline in the answer. Put the IDs of BOTH sources into source_ids. Give a short explanation. Do not invent actual service performance."
    }[role]
    sources = FIXTURE if role == "repair_writer" else {k: FIXTURE[k] for k in ("P1", "C1")}
    return [{"role": "system", "content": "Use only this fictional evidence. Return JSON matching the schema. Give one short factual explanation, not internal reasoning. " + instruction},
            {"role": "user", "content": json.dumps({"source_versions": sources, "schema": schema(role)})}]


def validate_output(role, content):
    """Explicit fixture checks, not a general semantic or legal quality evaluator."""
    try:
        value = json.loads(content)
        jsonschema.validate(value, schema(role))
    except (ValueError, TypeError, jsonschema.ValidationError):
        return {"valid": False, "issues": ["invalid_json_or_schema"]}
    issues = []
    allowed = {"P1", "C1", "D1"} if role == "repair_writer" else {"P1", "C1"}
    ids = [o["source_id"] for o in value["obligations"]] if role == "extractor" else value["source_ids"]
    if set(ids) != allowed or len(ids) != len(allowed):
        issues.append("missing_duplicate_or_unknown_source_ids")
    if not value["explanation"].strip() or len(value["explanation"]) > 800:
        issues.append("explanation_missing_or_too_long")
    if role == "extractor" and {o["source_id"]: o["deadline_minutes"] for o in value["obligations"]} != {"P1": 30, "C1": 60}:
        issues.append("incorrect_deadlines")
    if role == "auditor" and value["finding"] != "conflicting":
        issues.append("missed_conflict")
    if role == "critic" and (value["independent_finding"] != "conflicting" or value["judgment"] != "challenged"):
        issues.append("failed_independent_challenge")
    if role == "repair_writer" and ("30" not in value["clause"] or "60" in value["clause"]):
        issues.append("decision_not_applied")
    if role == "explainer" and not all(n in value["answer"] for n in ("30", "60")):
        issues.append("deadline_difference_not_explained")
    return {"valid": not issues, "issues": issues}


@contextmanager
def pilot_lock(path):
    """OS lock releases on crash; serializes this pilot across local processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("another_pilot_is_running") from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


async def bounded_post(url, payload, headers, timeout):
    async with httpx.AsyncClient(timeout=timeout, trust_env=False, follow_redirects=False) as connection:
        return await asyncio.wait_for(connection.post(url, json=payload, headers=headers), timeout)


def run(role, profile, output, values=None, *, candidate_model=None, explainer_suite=False):
    values = settings() if values is None else values
    config = model_config()
    budget = config["roles"][role]
    target = budget[profile]
    provider, model = target["provider"], target["model"]
    configured_model = model
    candidate_allowed = candidate_model in {"llama3.2:3b", "llama3.1:8b"} and role == "explainer" and provider == "ollama"
    if candidate_model:
        model = candidate_model
    report = {"started_at": stamp(), "role": role, "profile": profile, "provider": provider,
              "requested_model": model, "prompt_version": "bus-repair-v2" if role == "repair_writer" else "bus-v2" if role in {"extractor", "explainer"} else "bus-v1",
              "source_versions": FIXTURE if role == "repair_writer" else {k: FIXTURE[k] for k in ("P1", "C1")},
              "budgets": {"context_tokens": budget["context_tokens"], "output_tokens": budget["output_tokens"],
                          "timeout_seconds": min(config["local"]["timeout_seconds"], 120), "temperature": 0, "local_threads": 4},
              "input_sha256": sha(json.dumps(messages(role), sort_keys=True)), "runs": [],
              "status": "in_progress", "blockers": [], "quality_scope": "synthetic_fixture_checks_only"}
    if candidate_model:
        report.update(configured_model=configured_model, candidate_override=True)
    plans = [{"id": "bus-original", "messages": messages(role), "case": None}] * 4
    if explainer_suite:
        plans += [{"id": case["id"], "messages": explainer_cases.messages(case, schema("explainer")), "case": case}
                  for case in explainer_cases.CASES]
        report["development_suite"] = "explainer-dev-v1; five extra single requests, not held-out evaluation"
        report["development_validator_version"] = explainer_cases.VALIDATOR_VERSION
        report["development_expectations"] = [{"case_id": case["id"], "deadline_numbers": sorted(case["numbers"]),
                                                "relation": case["relation"]} for case in explainer_cases.CASES]
    def persist():
        save_json(output, report)
    def blocked(reason):
        report.update(status="blocked", blockers=reason if isinstance(reason, list) else [reason])
        persist()
        return report
    persist()
    if candidate_model and not candidate_allowed:
        return blocked("candidate_only_allowed_for_local_llama_explainer")
    if explainer_suite and (role != "explainer" or provider != "ollama"):
        return blocked("development_suite_only_allowed_for_local_explainer")
    allowed = LOCAL_MODELS if provider == "ollama" else CLOUD_MODELS if provider == "groq" else set()
    if not candidate_allowed and (model not in allowed or model not in config["local" if provider == "ollama" else "cloud"]["allowlist"]):
        return blocked("provider_or_model_not_allowlisted")
    if provider == "groq" and cloud_blockers(values):
        return blocked(cloud_blockers(values))
    # Byte count is a conservative upper bound for the text portion, with a template reserve.
    if any(len(json.dumps(plan["messages"]).encode()) + budget["output_tokens"] + 256 > budget["context_tokens"] for plan in plans):
        return blocked("context_budget_exceeded")
    base = local_url(values) if provider == "ollama" else "https://api.groq.com/openai/v1"
    headers = {} if provider == "ollama" else {"Authorization": "Bearer " + values["GROQ_API_KEY"]}
    started_local = False
    lock_stack = ExitStack()
    try:
        lock_stack.enter_context(pilot_lock(ROOT / "logs/v3-phase00/pilot.lock"))
        with client() as connection:
            if provider == "ollama":
                response = connection.get(base + "/api/tags")
                response.raise_for_status()
                installed = [m for m in response.json()["models"] if m["name"] == model]
                if not installed:
                    return blocked("model_not_installed")
                report["installed_model"] = installed[0]
                response = connection.post(base + "/api/show", json={"model": model})
                response.raise_for_status()
                license_text = response.json().get("license")
                if license_text:
                    license_path = ROOT / "docs/model_licenses" / (model.replace(":", "-") + "-" + installed[0]["digest"][:12] + ".txt")
                    license_path.parent.mkdir(parents=True, exist_ok=True)
                    license_path.write_text(license_text, encoding="utf-8")
                    report["license_sha256"] = sha(license_text)
                    report["license_file"] = str(license_path.relative_to(ROOT))
            else:
                response = connection.get(base + "/models", headers=headers)
                response.raise_for_status()
                report["catalog_model_ids"] = sorted(m["id"] for m in response.json()["data"])
                if model not in report["catalog_model_ids"]:
                    return blocked("model_absent_from_account_catalog")
            for index, plan in enumerate(plans):
                run_record = {"index": index, "condition": ("cold" if index == 0 else "warm") if provider == "ollama" else ("first_request" if index == 0 else "repeat_request"), "started_at": stamp()}
                if explainer_suite:
                    run_record.update(case_id=plan["id"], input_sha256=sha(json.dumps(plan["messages"], sort_keys=True)),
                                      prompt_version="explainer-dev-v1" if plan["case"] else report["prompt_version"],
                                      source_versions=plan["case"]["sources"] if plan["case"] else report["source_versions"])
                if provider == "ollama":
                    response = connection.get(base + "/api/ps")
                    response.raise_for_status()
                    loaded = response.json()["models"]
                    if index == 0 and loaded:
                        return blocked("cold_run_requires_no_loaded_models_no_user_model_evicted")
                    if index > 0 and (len(loaded) != 1 or loaded[0].get("digest") != installed[0]["digest"]):
                        return blocked("warm_model_state_not_verified")
                    payload = {"model": model, "messages": plan["messages"], "format": schema(role), "stream": False,
                               "keep_alive": config["local"]["keep_alive"], "options": {"temperature": 0, "num_ctx": budget["context_tokens"], "num_predict": budget["output_tokens"], "num_thread": 4}}
                    url = base + "/api/chat"
                    started_local = True
                else:
                    # Include first call: successive CLI invocations share the lock,
                    # so they cannot bypass the spacing at invocation boundaries.
                    time.sleep(60 / min(config["cloud"]["pilot_requests_per_minute"], 6))
                    payload = {"model": model, "messages": messages(role), "temperature": 0,
                               "max_completion_tokens": budget["output_tokens"],
                               "response_format": {"type": "json_schema", "json_schema": {"name": "bus_pilot", "strict": True, "schema": schema(role)}}}
                    url = base + "/chat/completions"
                started = time.perf_counter()
                try:
                    response = asyncio.run(bounded_post(url, payload, headers, min(config["local"]["timeout_seconds"], 120)))
                    run_record["wall_seconds"] = round(time.perf_counter() - started, 4)
                    run_record["http_status"] = response.status_code
                    retry_after = response.headers.get("retry-after", "")
                    if response.status_code == 429 and retry_after.isdigit():
                        run_record["retry_after_seconds"] = int(retry_after)
                    response.raise_for_status()
                    body = response.json()
                    if provider == "ollama":
                        content = body["message"]["content"]
                        run_record["timings_seconds"] = {k: body[k] / 1e9 for k in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration") if k in body}
                        run_record["tokens"] = {k: body.get(k) for k in ("prompt_eval_count", "eval_count")}
                        run_record["finish_reason"] = body.get("done_reason")
                        loaded_response = connection.get(base + "/api/ps")
                        loaded_response.raise_for_status()
                        run_record["loaded_models"] = loaded_response.json()["models"]
                    else:
                        content = body["choices"][0]["message"].get("content") or ""
                        run_record["tokens"] = body.get("usage", {})
                        run_record["finish_reason"] = body["choices"][0].get("finish_reason")
                    # Never persist reasoning, headers, error bodies or provider credentials.
                    secret = values.get("GROQ_API_KEY")
                    if secret:
                        content = content.replace(secret, "[REDACTED]")
                    validation = explainer_cases.validate(plan["case"], content, schema(role)) if plan["case"] else validate_output(role, content)
                    run_record.update(actual_model=body.get("model"), content=content, validation=validation)
                    if body.get("model") != model:
                        run_record["validation"]["valid"] = False
                        run_record["validation"]["issues"].append("actual_model_mismatch")
                    if run_record["finish_reason"] in {"length", "max_tokens"}:
                        run_record["validation"]["valid"] = False
                        run_record["validation"]["issues"].append("output_truncated")
                    run_record["status"] = "passed" if run_record["validation"]["valid"] else "failed_validation"
                except Exception as exc:
                    run_record.update(status="failed_request", error_type=type(exc).__name__, wall_seconds=round(time.perf_counter() - started, 4))
                    report["runs"].append(run_record)
                    return blocked("remaining_runs_not_attempted_after_request_failure")
                report["runs"].append(run_record)
                persist()
            report["status"] = "passed" if all(r["status"] == "passed" for r in report["runs"]) else "failed_validation"
    except Exception as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            report["preflight_http_status"] = exc.response.status_code
        return blocked(type(exc).__name__)
    finally:
        if started_local:
            try:
                with client(timeout=10) as connection:
                    response = connection.post(base + "/api/generate", json={"model": model, "keep_alive": 0, "stream": False})
                    response.raise_for_status()
                    report["cleanup"] = "requested_own_model_unload"
            except Exception as exc:
                report["cleanup"] = "unload_unverified_" + type(exc).__name__
        report["finished_at"] = stamp()
        persist()
        lock_stack.close()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=ROLES, required=True)
    parser.add_argument("--profile", choices=("hybrid", "offline"), default="hybrid")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--candidate-model", choices=["llama3.2:3b", "llama3.1:8b"], help="Explicit local explainer experiment; does not change configured mappings")
    parser.add_argument("--explainer-suite", action="store_true", help="Add five frozen fictional development cases after the four baseline requests")
    args = parser.parse_args()
    output = args.output or ROOT / "logs/v3-phase00" / (args.profile + "-" + args.role + "-" + uuid.uuid4().hex[:8] + ".json")
    if output.exists():
        parser.error("Output already exists; choose a new path to preserve earlier evidence")
    result = run(args.role, args.profile, output, candidate_model=args.candidate_model, explainer_suite=args.explainer_suite)
    print(json.dumps({"status": result["status"], "role": args.role, "output": str(output), "blockers": result["blockers"]}))
    raise SystemExit(0 if result["status"] == "passed" else 2)
