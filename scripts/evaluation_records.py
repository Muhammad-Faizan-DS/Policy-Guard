"""Select scored runs from one dataset and profile without rerunning inference."""
import hashlib
import json
from pathlib import Path

DATASET = Path(__file__).resolve().parents[1] / "data/evaluation_v1/bundles.json"
VARIANTS = ("five_model", "single_model_baseline", "no_critic_ablation")


def read_records(paths, dataset_bytes, profile):
    fingerprint = hashlib.sha256(dataset_bytes).hexdigest()
    for path in paths:
        run = json.loads(path.read_text(encoding="utf-8"))
        if run.get("dataset_sha256") == fingerprint and run.get("profile") == profile:
            yield path, run


def is_terminal(run):
    variants = run.get("variants", {})
    return (run.get("status") in {"completed", "partial"}
            and set(variants) == set(VARIANTS)
            and all(isinstance(v.get("score"), dict) and v["score"] for v in variants.values()))


def scored_cases(records, split, allowed_ids):
    selected = {}
    for _, run in sorted(records, key=lambda item: item[1]["started_at_unix"]):
        case = run["scenario_id"]
        if case not in allowed_ids or run["split"] != split or not is_terminal(run):
            continue
        if split == "development" or case not in selected:
            selected[case] = run
    return selected
