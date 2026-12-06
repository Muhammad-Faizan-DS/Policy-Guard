"""Summarize only recorded v1 evaluation results; no model calls are made."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evaluation_records import DATASET, VARIANTS, read_records, scored_cases


def nearest_p95(values):
    return sorted(values)[math.ceil(.95 * len(values)) - 1] if values else None


def one_vs_rest(rows, label):
    tp = sum(row["expected_classification"] == label and row["predicted"] == label for row in rows)
    fp = sum(row["expected_classification"] != label and row["predicted"] == label for row in rows)
    fn = sum(row["expected_classification"] == label and row["predicted"] != label for row in rows)
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None}


def summarize(paths: list[Path], split: str = "development", profile: str = "hybrid") -> dict:
    dataset_bytes = DATASET.read_bytes()
    dataset = json.loads(dataset_bytes)
    records = list(read_records(paths, dataset_bytes, profile))
    result = {"dataset_id": dataset["dataset_id"], "split": split, "profile": profile,
              "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
              "label_review": "author-authored; not independently human reviewed",
              "variants": {}}
    selected = {}
    for partition in ("development", "heldout"):
        ids = {case["scenario_id"] for bundle in dataset["bundles"] if bundle["split"] == partition
               for case in bundle["scenarios"]}
        selected[partition] = scored_cases(records, partition, ids)
        result[f"{partition}_scenarios_total"] = len(ids)
        result[f"{partition}_scenarios_pending"] = len(ids - selected[partition].keys())
        if partition == split:
            result["pending_scenario_ids"] = sorted(ids - selected[partition].keys())
    raw = selected[split].values()
    result["scenario_count"] = len(raw)
    result["selected_runs"] = {run["scenario_id"]: run["run_id"] for run in raw}
    result["terminal_status_counts"] = dict(Counter(run["status"] for run in raw))
    classes = ("aligned", "conflicting", "missing", "unclear", "not_applicable")
    for variant_name in VARIANTS:
        cases = []
        critic_cases = []
        stage_times = []
        variant_walls = []
        extraction_p = []
        extraction_r = []
        citation_support = []
        citation_total = citation_supported = failures = 0
        model_ids = set()
        abstention = []
        revisions = []
        errors = Counter()
        abstention_attempted = 0
        expected_quotes_correct = expected_quotes_total = 0
        for run in raw:
            variant = run["variants"].get(variant_name)
            if not variant:
                continue
            score = variant.get("score", {})
            stage_name = "single_model" if variant_name == "single_model_baseline" else "auditor"
            predicted = score.get("single_model_classification") if stage_name == "single_model" else score.get("auditor_classification")
            if score.get("expected_classification") is not None:
                cases.append({"expected_classification": score["expected_classification"], "predicted": predicted})
                if "critic" in variant.get("stages", {}):
                    critic_cases.append({"expected_classification": score["expected_classification"],
                                         "predicted": score.get("critic_classification")})
            if score.get("extraction_exact_requirement_precision") is not None:
                extraction_p.append(score["extraction_exact_requirement_precision"])
                extraction_r.append(score["extraction_exact_requirement_recall"])
            if score.get("citation_support_rate") is not None:
                citation_support.append(score["citation_support_rate"])
            citation_total += score.get("citation_quotes_total", 0)
            citation_supported += score.get("supported_citation_quotes", 0)
            if score.get("abstention_correct") is not None:
                abstention.append(score["abstention_correct"])
            if "explainer" in variant["stages"] or (stage_name == "single_model" and score["expected_classification"] is None):
                abstention_attempted += 1
            quote_recall = score.get("expected_quote_support", {})
            expected_quotes_correct += quote_recall.get("correct", 0)
            expected_quotes_total += quote_recall.get("total", 0)
            # The single-model audit baseline does not run a repair writer;
            # absence of that stage is outside its revision-quality scope.
            if score.get("revision_quality_pass") is not None and "repair_writer" in variant.get("stages", {}):
                revisions.append(score["revision_quality_pass"])
            if not variant.get("wall_time_incomplete"):
                variant_walls.append(variant["wall_s"])
            for stage in variant["stages"].values():
                if stage.get("elapsed_s") is not None:
                    stage_times.append(stage["elapsed_s"])
                if not stage.get("valid"):
                    failures += 1
                    errors[stage.get("error") or "unspecified"] += 1
                if stage.get("actual_model"):
                    model_ids.add(stage["actual_model"])
        result["variants"][variant_name] = {
            "classification_cases": len(cases),
            "classification_accuracy": sum(c["expected_classification"] == c["predicted"] for c in cases) / len(cases) if cases else None,
            "classification_per_class": {label: one_vs_rest(cases, label) for label in classes},
            "critic_classification_cases": len(critic_cases),
            "critic_classification_accuracy": (sum(c["expected_classification"] == c["predicted"] for c in critic_cases) / len(critic_cases)) if critic_cases else None,
            "critic_classification_per_class": {label: one_vs_rest(critic_cases, label) for label in classes} if critic_cases else None,
            "extraction_case_count": len(extraction_p),
            "exact_requirement_sets": sum(p == 1 and r == 1 for p, r in zip(extraction_p, extraction_r)),
            "mean_exact_requirement_precision": sum(extraction_p) / len(extraction_p) if extraction_p else None,
            "mean_exact_requirement_recall": sum(extraction_r) / len(extraction_r) if extraction_r else None,
            "citation_case_count": len(citation_support),
            "supported_citation_quotes": citation_supported, "citation_quotes_total": citation_total,
            "mean_supported_citation_rate": citation_supported / citation_total if citation_total else None,
            "expected_quotes_found": expected_quotes_correct, "expected_quotes_total": expected_quotes_total,
            "abstention_attempted": abstention_attempted, "abstention_correct": sum(abstention),
            "abstention_cases": len(abstention), "abstention_accuracy": sum(abstention) / len(abstention) if abstention else None,
            "revision_cases": len(revisions), "revision_quality_rate": sum(revisions) / len(revisions) if revisions else None,
            "model_call_count": len(stage_times), "model_call_p50_s": statistics.median(stage_times) if stage_times else None,
            "model_call_p95_s": nearest_p95(stage_times),
            "scenario_wall_p95_s": nearest_p95(variant_walls),
            "scenario_wall_cases": len(variant_walls), "stage_errors": dict(sorted(errors.items())),
            "invalid_or_failed_stages": failures, "actual_model_ids": sorted(model_ids),
        }
    return result


def write_evidence(paths, summary, directory):
    """Export the selected synthetic responses without local paths or provider headers."""
    runs = []
    for _, run in read_records(paths, DATASET.read_bytes(), summary["profile"]):
        if summary["selected_runs"].get(run["scenario_id"]) != run["run_id"]:
            continue
        variants = {}
        for name, variant in run["variants"].items():
            stages = {}
            for role, stage in variant["stages"].items():
                stages[role] = {key: stage.get(key) for key in (
                    "provider", "actual_model", "prompt_hash", "input_hash", "budget",
                    "elapsed_s", "valid", "error", "raw_output")}
                stages[role]["usage"] = {key: value for key, value in stage.get("usage", {}).items()
                                          if key in {"input_tokens", "output_tokens"}}
            variants[name] = {"stages": stages, "score": variant["score"], "wall_s": variant["wall_s"],
                              "wall_time_incomplete": variant.get("wall_time_incomplete", False)}
        runs.append({"scenario_id": run["scenario_id"], "run_id": run["run_id"], "status": run["status"],
                     "critic_refinement": run.get("critic_prompt_refinement"), "variants": variants})
    directory.mkdir(parents=True, exist_ok=True)
    evidence = {"summary": summary, "cases": sorted(runs, key=lambda case: case["scenario_id"])}
    output = directory / (summary["split"] + ".json")
    output.write_text(json.dumps(evidence, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Raw logs/v3-phase08/eval-v1-*.json files")
    parser.add_argument("--split", choices=("development", "heldout"), default="development")
    parser.add_argument("--profile", choices=("hybrid", "offline"), default="hybrid")
    parser.add_argument("--output", type=Path, default=ROOT / "logs" / "v3-phase08" / "summary.json")
    parser.add_argument("--evidence-dir", type=Path, help="Also export selected synthetic responses and scores")
    args = parser.parse_args()
    paths = args.paths or sorted((ROOT / "logs" / "v3-phase08").glob("eval-v1-*.json"))
    if not paths:
        raise SystemExit("No evaluation results recorded; no scores were generated")
    summary = summarize(paths, args.split, args.profile)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if args.evidence_dir:
        write_evidence(paths, summary, args.evidence_dir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
