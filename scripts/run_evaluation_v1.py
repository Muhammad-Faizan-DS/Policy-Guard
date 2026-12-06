"""Run one explicitly selected fictional v1 evaluation case with real adapters."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import time
from uuid import uuid4

import yaml

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
from backend.app.audit_output import Assessment, ChatOutput, Extraction, RevisionOutput, validated
from backend.app.model_adapters import Adapters, ProviderError, Target
from backend.app.model_router import build_request
from backend.app.settings import load_settings
from backend.app.process_lock import worker_process_lock
from scripts.evaluation_records import DATASET, read_records, scored_cases

LLAMA = "llama3.1:8b"


def digest(value: object) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def p95(values: list[float]) -> float | None:
    return sorted(values)[math.ceil(.95 * len(values)) - 1] if values else None


def metric(items: list[bool]) -> dict:
    return {"correct": sum(items), "total": len(items), "accuracy": sum(items) / len(items) if items else None}


def score(case: dict, sources: dict, variant: dict) -> dict:
    audit = variant.get("auditor", {}).get("parsed") or variant.get("single_model", {}).get("parsed") or {}
    critic = variant.get("critic", {}).get("parsed") or {}
    chat = variant.get("explainer", {}).get("parsed") or variant.get("single_model", {}).get("parsed") or {}
    extraction = variant.get("extractor", {}).get("parsed") or {}
    revision = variant.get("repair_writer", {}).get("parsed") or {}
    supported = []
    for stage in ("auditor", "critic", "single_model", "explainer", "repair_writer"):
        parsed = (variant.get(stage) or {}).get("parsed") or {}
        candidates = parsed.get("quotes", [])
        for quote in candidates:
            supported.append(quote.get("source_id") in sources and quote.get("quote", "") in sources[quote["source_id"]]["text"])
        for edit in parsed.get("edits", []):
            supported.append(edit.get("source_id") in sources and edit.get("before", "") in sources[edit["source_id"]]["text"])
    expected = case["expected_classification"]
    finding = audit.get("classification")
    critic_finding = critic.get("classification")
    single = (variant.get("single_model") or {}).get("parsed") or {}
    expected_revision = case.get("revision", {}).get("required", False)
    edits = revision.get("edits", [])
    revision_ok = (not expected_revision) if not expected_revision else bool(edits) and all(
        item["before"] in sources.get(item["source_id"], {}).get("text", "") and
        all(term.lower() in item["after"].lower() for term in case["revision"]["required_after_terms"])
        for item in edits)
    extraction_expected = {s["requirement"] for s in variant.get("all_bundle_scenarios", [])
                           if s["kind"] != "unsupported_operational_question"}
    extraction_predicted = {x["quote"] for x in extraction.get("requirements", [])}
    exact_quotes = []
    quote_support, revision_span_support = [], []
    for field, source_key in (("policy_quote", "P1"), ("contract_quote", "C1")):
        expected_quote = case.get(field)
        if expected_quote:
            exact_quotes.append(any(q.get("source_id") == source_key and q.get("quote") == expected_quote
                                   for q in (audit.get("quotes", []) + critic.get("quotes", []) + single.get("quotes", []))))
    for stage in ("auditor", "critic", "single_model", "explainer"):
        parsed = (variant.get(stage) or {}).get("parsed") or {}
        for quote in parsed.get("quotes", []):
            source = sources.get(quote.get("source_id"), {}).get("text", "")
            quote_support.append(bool(quote.get("quote")) and quote["quote"] in source)
    for edit in revision.get("edits", []):
        source = sources.get(edit.get("source_id"), {}).get("text", "")
        revision_span_support.append(bool(edit.get("before")) and edit["before"] in source)
    return {
        "expected_classification": expected,
        "auditor_classification": finding,
        "auditor_classification_correct": finding == expected if expected else None,
        "critic_classification": critic_finding,
        "critic_classification_correct": critic_finding == expected if expected is not None and variant.get("critic") else None,
        "single_model_classification": single.get("classification"),
        "single_model_classification_correct": single.get("classification") == expected if expected is not None else None,
        "citation_support_rate": sum(quote_support) / len(quote_support) if quote_support else None,
        "supported_citation_quotes": sum(quote_support), "citation_quotes_total": len(quote_support),
        "supported_revision_spans": sum(revision_span_support), "revision_spans_total": len(revision_span_support),
        "expected_quote_support": metric(exact_quotes),
        "abstention_expected": case["expected_abstention"],
        "abstention_correct": chat.get("insufficient") == case["expected_abstention"] if "insufficient" in chat else None,
        "extraction_exact_requirement_precision": (len(extraction_predicted & extraction_expected) / len(extraction_predicted) if extraction_predicted else 0.0) if variant.get("extractor") else None,
        "extraction_exact_requirement_recall": (len(extraction_predicted & extraction_expected) / len(extraction_expected) if extraction_expected else None) if variant.get("extractor") else None,
        "revision_quality_pass": revision_ok if expected_revision else None,
    }


class Runner:
    def __init__(self, profile: str, allow_groq_free: bool):
        self.settings = load_settings()
        if allow_groq_free:
            if not self.settings.free_confirmed or not self.settings.groq_key.get_secret_value():
                raise SystemExit("Synthetic Groq evaluation requires the configured Free confirmation and local key")
            self.settings = self.settings.model_copy(update={"cloud_enabled": True})
        self.config = yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
        self.adapters = Adapters(self.settings)
        self.profile = profile
        self.allow_groq_free = allow_groq_free
        self.catalogs: dict[str, set[str]] = {}
        self.last_groq = 0.0

    async def catalog(self, provider: str) -> set[str]:
        if provider not in self.catalogs:
            self.catalogs[provider] = await self.adapters.catalog(provider)
        return self.catalogs[provider]

    def call(self, role: str, kind, sources: dict, *, model: str | None = None, provider: str | None = None,
             policy_id: str | None = None, question: str | None = None,
             exhaustive: bool = False) -> dict:
        role_config = self.config["roles"][role]
        placement = role_config[self.profile]
        provider, selected_model = (provider or placement["provider"]), (model or placement["model"])
        if provider == "groq":
            if not self.allow_groq_free or not self.settings.free_confirmed or not self.settings.groq_key.get_secret_value():
                raise ProviderError("groq_free_confirmation_or_key_required")
            # Six requests/minute is the configured Free-plan guard. Keep calls
            # at least ten seconds apart, independent of model-level API headers.
            wait = 10 - (time.monotonic() - self.last_groq)
            if wait > 0:
                time.sleep(wait)
        if selected_model not in asyncio.run(self.catalog(provider)):
            raise ProviderError("model_unavailable")
        messages, schema = build_request(role, kind, sources, policy_id=policy_id,
            exhaustive=exhaustive, question=question)
        target = Target(provider, selected_model, role_config["context_tokens"], role_config["output_tokens"],
                        self.config["local"].get("keep_alive", 0) if role == "explainer" else 0)
        started = time.perf_counter()
        generated = None
        try:
            result = asyncio.run(self.adapters.generate(target, messages, schema, cloud_authorized=(provider != "groq" or self.allow_groq_free)))
            generated = result
            parsed = validated(kind, result.content, sources, policy_id=policy_id, exhaustive=exhaustive)
            if provider == "groq":
                self.last_groq = time.monotonic()
            return {"provider": provider, "actual_model": result.model, "prompt_version": role,
                    "prompt_hash": digest(messages), "input_hash": digest(sources), "budget": target.__dict__,
                    "elapsed_s": time.perf_counter() - started, "usage": result.usage, "valid": True,
                    "parsed": parsed.model_dump(), "raw_output": result.content, "error": None}
        except ProviderError as error:
            if provider == "groq":
                self.last_groq = time.monotonic()
            return {"provider": provider, "actual_model": selected_model, "prompt_version": role,
                    "prompt_hash": digest(messages), "input_hash": digest(sources), "budget": target.__dict__,
                    "elapsed_s": time.perf_counter() - started, "usage": {}, "valid": False,
                    "parsed": None, "raw_output": None, "error": error.code}
        except (ValueError, TypeError) as error:
            issue = str(error) if str(error) in {"fabricated_source_or_quote", "unsupported_numeric_assertion", "missing_requires_complete_search", "contract_evidence_required", "policy_evidence_required", "deadline_comparison_contradicted", "matching_quote_must_be_contract_evidence", "chat_citations_required"} else "schema_or_evidence_mismatch"
            return {"provider": provider, "actual_model": generated.model if generated else selected_model, "prompt_version": role,
                    "prompt_hash": digest(messages), "input_hash": digest(sources), "budget": target.__dict__,
                    "elapsed_s": time.perf_counter() - started, "usage": generated.usage if generated else {}, "valid": False,
                    "parsed": None, "raw_output": generated.content if generated else None, "error": issue}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--profile", choices=("hybrid", "offline"), default="hybrid")
    parser.add_argument("--allow-groq-free", action="store_true", help="Explicitly permit synthetic-only Groq Free calls")
    parser.add_argument("--final-heldout", action="store_true", help="Unlock held-out inference only after every development case and variant has a saved terminal result")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "logs" / "v3-phase08")
    args = parser.parse_args()
    with worker_process_lock(args.output_dir / ".evaluation-lock"):
        return run_case(args)


def run_case(args) -> int:
    dataset_bytes = DATASET.read_bytes()
    dataset = json.loads(dataset_bytes)
    all_cases = []
    bundle_by_case = {}
    for bundle in dataset["bundles"]:
        for case in bundle["scenarios"]:
            all_cases.append(case)
            bundle_by_case[case["scenario_id"]] = bundle
    selected = next((case for case in all_cases if case["scenario_id"] == args.scenario_id), None)
    if selected is None:
        raise SystemExit("Unknown scenario ID")
    bundle = bundle_by_case[selected["scenario_id"]]
    checkpoint = None
    if bundle["split"] == "heldout":
        if not args.final_heldout:
            raise SystemExit("Held-out data is locked; use --final-heldout only after development protocol freeze")
        development_ids = {case["scenario_id"] for item in dataset["bundles"] if item["split"] == "development" for case in item["scenarios"]}
        records = list(read_records(args.output_dir.glob("eval-v1-*.json"), dataset_bytes, args.profile))
        missing = development_ids - scored_cases(records, "development", development_ids).keys()
        if missing:
            raise SystemExit("Held-out lock: missing scored development cases: " + ",".join(sorted(missing)))
        if args.scenario_id in scored_cases(records, "heldout", {args.scenario_id}):
            print(f"{args.scenario_id} already scored; reusing its first terminal run.")
            return 0
        checkpoints = [(path, run) for path, run in records if run["scenario_id"] == args.scenario_id
                       and run["split"] == "heldout" and run["status"] == "running"]
        if len(checkpoints) > 1:
            raise SystemExit("Multiple unfinished checkpoints for this case; inspect before resuming")
        checkpoint = next(iter(checkpoints), None)
    unsupported = selected["expected_classification"] is None
    assess_sources = {"P1": {"kind": "policy", "text": bundle["policy"] if unsupported else selected["requirement"]},
                      "C1": {"kind": "contract", "text": bundle["contract"]}}
    extractor_sources = {"P1": {"kind": "policy", "text": bundle["policy"]}}
    runner = Runner(args.profile, args.allow_groq_free)
    identifier = uuid4().hex[:8]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result_path = args.output_dir / f"eval-v1-{identifier}.json"
    result = {"run_id": identifier, "dataset_id": dataset["dataset_id"], "dataset_sha256": digest(DATASET.read_bytes()),
              "scenario_id": selected["scenario_id"], "bundle_id": bundle["bundle_id"], "split": bundle["split"],
              "profile": args.profile, "label_status": dataset["label_status"], "heldout_accessed": bundle["split"] == "heldout",
              "started_at_unix": time.time(), "variants": {}, "status": "running"}
    if checkpoint:
        result_path, result = checkpoint

    def save():
        temporary = result_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for attempt in range(6):
            try:
                temporary.replace(result_path)
                break
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 5:
                    raise
                time.sleep(0.1 * (2 ** attempt))

    def measured_variant(name: str, stages: list[tuple[str, str, object, dict, dict]]):
        variant = result["variants"].setdefault(name,
            {"all_bundle_scenarios": bundle["scenarios"], "stages": {}, "wall_s": 0.0})
        if "score" in variant:
            return
        previous_wall = variant["wall_s"]
        if variant["stages"] and not previous_wall:
            # Older checkpoints persisted outputs but only timed a finished variant.
            variant["wall_time_incomplete"] = True
        save()
        start = time.perf_counter()
        for stage, role, kind, sources, kwargs in stages:
            if stage in variant["stages"]:
                continue
            try:
                value = runner.call(role, kind, sources, **kwargs)
            except (ProviderError, OSError) as error:
                value = {"valid": False, "actual_model": None, "elapsed_s": 0.0, "usage": {},
                         "parsed": None, "raw_output": None, "error": error.code if isinstance(error, ProviderError) else type(error).__name__}
            except Exception as error:
                # Preserve the case and continue other variants even if an
                # unexpected adapter/harness exception escapes its normal
                # provider/schema error handling. Store only the exception type.
                value = {"valid": False, "actual_model": None, "elapsed_s": 0.0, "usage": {},
                         "parsed": None, "raw_output": None,
                         "error": "evaluation_harness_" + type(error).__name__}
            variant["stages"][stage] = value
            variant["wall_s"] = previous_wall + time.perf_counter() - start
            save()
        variant["wall_s"] = previous_wall + time.perf_counter() - start
        variant["score"] = score(selected, assess_sources, {**variant["stages"], "all_bundle_scenarios": bundle["scenarios"]})
        result["variants"][name] = variant
        save()

    extractor = ("extractor", "extractor", Extraction, extractor_sources, {})
    auditor = None if unsupported else ("auditor", "auditor", Assessment, assess_sources, {"policy_id": "P1", "exhaustive": True})
    critic = None if unsupported else ("critic", "critic", Assessment, assess_sources, {"policy_id": "P1", "exhaustive": True})
    writer = None
    if selected.get("revision", {}).get("required"):
        revision_sources = {"D1": {"kind": "decision", "text": selected["revision"]["decision"]},
                            "P1": {"kind": "policy", "text": selected["requirement"]},
                            "C1": {"kind": "contract", "text": bundle["contract"]}}
        writer = ("repair_writer", "repair_writer", RevisionOutput, revision_sources, {})
    explainer = ("explainer", "explainer", ChatOutput, assess_sources, {"policy_id": None, "question": selected["question"]})

    full_stages = [extractor] + ([auditor, critic] if auditor else []) + ([writer] if writer else []) + [explainer]
    measured_variant("five_model", full_stages)
    if unsupported:
        single = ("single_model", "explainer", ChatOutput, assess_sources,
                  {"model": LLAMA, "provider": "ollama", "question": selected["question"]})
    else:
        single = ("single_model", "auditor", Assessment, assess_sources,
                  {"model": LLAMA, "provider": "ollama", "policy_id": "P1", "exhaustive": True})
    measured_variant("single_model_baseline", [single])
    no_critic = [extractor] + ([auditor] if auditor else []) + ([writer] if writer else []) + [explainer]
    measured_variant("no_critic_ablation", no_critic)
    result["completed_at_unix"] = time.time()
    result["status"] = "completed" if all(all(stage.get("valid") for stage in variant["stages"].values())
                                             for variant in result["variants"].values()) else "partial"
    result["artifacts"] = {"result_file": str(result_path), "scenario_count_completed": 1}
    save()
    print(json.dumps({"status": result["status"], "result": str(result_path),
                      "variants": {name: {"wall_s": round(value["wall_s"], 2), "score": value["score"],
                                           "actual_models": sorted({stage.get("actual_model") for stage in value["stages"].values() if stage.get("actual_model")})}
                                   for name, value in result["variants"].items()},
                      "artifacts": result["artifacts"]}, indent=2))
    return 0 if result["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
