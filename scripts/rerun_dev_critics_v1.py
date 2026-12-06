"""Re-evaluate only the independent Critic on development cases using a frozen dev refinement."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.audit_output import Assessment
from backend.app.model_adapters import ProviderError
from scripts.run_evaluation_v1 import DATASET, Runner, score


def main() -> int:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    cases = []
    for bundle in dataset["bundles"]:
        if bundle["split"] != "development":
            continue
        for case in bundle["scenarios"]:
            if case["expected_classification"] is not None:
                cases.append((bundle, case))
    log_dir = ROOT / "logs" / "v3-phase08"
    log_dir.mkdir(parents=True, exist_ok=True)
    runner = Runner("hybrid", allow_groq_free=False)
    generated = []
    latest_by_scenario = {}
    for path in log_dir.glob("eval-v1-*.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if item.get("split") == "development":
            prior = latest_by_scenario.get(item.get("scenario_id"))
            if prior is None or item.get("started_at_unix", 0) > prior[0].get("started_at_unix", 0):
                latest_by_scenario[item["scenario_id"]] = (item, path)

    for bundle, case in cases:
        if case["scenario_id"] not in latest_by_scenario:
            raise SystemExit("Missing completed development result for " + case["scenario_id"])
        source_result, source_path = latest_by_scenario[case["scenario_id"]]
        if "score" not in source_result.get("variants", {}).get("five_model", {}):
            raise SystemExit("Incomplete development result for " + case["scenario_id"])
        existing_critic = source_result.get("variants", {}).get("five_model", {}).get("stages", {}).get("critic", {})
        if source_result.get("critic_prompt_refinement", "").startswith("development-only classification rules v3") and existing_critic.get("valid"):
            print(json.dumps({"scenario_id": case["scenario_id"], "skipped": "valid v3 critic result already exists"}))
            continue
        sources = {"P1": {"kind": "policy", "text": case["requirement"]},
                   "C1": {"kind": "contract", "text": bundle["contract"]}}
        try:
            stage = runner.call("critic", Assessment, sources, policy_id="P1", exhaustive=True)
        except (ProviderError, OSError) as error:
            stage = {"provider": "ollama", "actual_model": None, "prompt_version": "critic",
                     "prompt_hash": None, "input_hash": None, "budget": {}, "elapsed_s": 0.0,
                     "usage": {}, "valid": False, "parsed": None, "raw_output": None,
                     "error": error.code if isinstance(error, ProviderError) else type(error).__name__}
        except Exception as error:
            stage = {"provider": "ollama", "actual_model": None, "prompt_version": "critic",
                     "prompt_hash": None, "input_hash": None, "budget": {}, "elapsed_s": 0.0,
                     "usage": {}, "valid": False, "parsed": None, "raw_output": None,
                     "error": "evaluation_harness_" + type(error).__name__}
        updated = json.loads(json.dumps(source_result))
        updated["run_id"] = uuid4().hex[:8]
        updated["started_at_unix"] = time.time()
        updated["critic_prompt_refinement"] = "development-only classification rules v3; no held-out access"
        updated["variants"]["five_model"]["stages"]["critic"] = stage
        variant = updated["variants"]["five_model"]
        old_critic_time = source_result["variants"]["five_model"]["stages"].get("critic", {}).get("elapsed_s", 0.0) or 0.0
        updated["variants"]["five_model"]["wall_s"] = max(0.0, variant["wall_s"] - old_critic_time) + (stage.get("elapsed_s", 0.0) or 0.0)
        updated["variants"]["five_model"]["score"] = score(case, sources,
            {**variant["stages"], "all_bundle_scenarios": bundle["scenarios"]})
        updated["completed_at_unix"] = time.time()
        path = log_dir / f"eval-v1-criticv3-{case['scenario_id']}-{updated['run_id']}.json"
        path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        generated.append({"scenario_id": case["scenario_id"], "source_result": str(source_path),
                          "result": str(path), "valid": stage["valid"], "actual_model": stage.get("actual_model"),
                          "classification": (stage.get("parsed") or {}).get("classification"),
                          "error": stage.get("error")})
        print(json.dumps(generated[-1], ensure_ascii=False))
    print(json.dumps({"dev_critic_reruns": len(generated), "heldout_accessed": False,
                      "variants": {"five_model": "updated critic-only evidence on same case",
                                   "single_model_baseline": "preserved original development run",
                                   "no_critic_ablation": "preserved original development run"}}, indent=2))
    return 0 if all(item["valid"] for item in generated) else 2


if __name__ == "__main__":
    raise SystemExit(main())
