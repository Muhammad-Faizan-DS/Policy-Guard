"""Check structure, split balance, exact evidence labels and fictional identifiers."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "evaluation_v1" / "bundles.json"


def validate() -> dict:
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    bundles = data["bundles"]
    assert len(bundles) == 10
    assert len({b["bundle_id"] for b in bundles}) == 10
    assert sum(b["split"] == "development" for b in bundles) == 4
    assert sum(b["split"] == "heldout" for b in bundles) == 6
    assert data["labels_are_model_independent"] is False
    scenario_ids = set()
    domains = set()
    for bundle in bundles:
        assert len(bundle["scenarios"]) == 3
        domains.add(bundle["industry"])
        for case in bundle["scenarios"]:
            assert case["scenario_id"] not in scenario_ids
            scenario_ids.add(case["scenario_id"])
            if case["kind"] != "unsupported_operational_question":
                assert case["requirement"] in bundle["policy"], case["scenario_id"]
            if case["policy_quote"]:
                assert case["policy_quote"] in bundle["policy"], case["scenario_id"]
            if case["contract_quote"]:
                assert case["contract_quote"] in bundle["contract"], case["scenario_id"]
            revision = case["revision"]
            if revision["required"]:
                assert revision["before"] in bundle["contract"], case["scenario_id"]
                assert revision["required_after_terms"]
    assert len(scenario_ids) == 30
    assert any(not b["industry"].startswith("school") for b in bundles)
    assert any(b["industry"].startswith("hotel") for b in bundles)
    return {"bundles": len(bundles), "development_bundles": 4, "heldout_bundles": 6,
            "scenarios": len(scenario_ids), "development_scenarios": 12, "heldout_scenarios": 18,
            "domains": sorted(domains), "labels_independently_reviewed": False}


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
