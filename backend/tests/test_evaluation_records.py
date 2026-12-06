"""Interrupted final evaluations must retain failures and never resample a saved stage."""
import argparse
import hashlib
import json

from scripts import run_evaluation_v1 as evaluator
from scripts import summarize_evaluation_v1 as report
from scripts.evaluation_records import VARIANTS


def test_scored_records_ignore_incomplete_runs_and_keep_first_heldout(tmp_path):
    fingerprint = hashlib.sha256(report.DATASET.read_bytes()).hexdigest()
    score = {"expected_classification": "aligned"}
    variant = {"wall_s": 2, "stages": {}, "score": score}
    paths = []

    def record(case, started, status, profile="hybrid", digest=fingerprint):
        path = tmp_path / f"eval-v1-{started}.json"
        path.write_text(json.dumps({"scenario_id": case, "run_id": str(started),
            "split": "development" if case.startswith("D") else "heldout", "profile": profile,
            "dataset_sha256": digest, "started_at_unix": started, "status": status,
            "variants": {name: variant for name in VARIANTS} if status != "running" else {}}))
        paths.append(path)

    record("D01-S01", 1, "partial")
    record("D01-S01", 2, "completed")
    record("D01-S01", 3, "running")
    record("H05-S01", 4, "partial")
    record("H05-S01", 5, "completed")
    record("H05-S02", 6, "completed", profile="offline")
    record("H05-S03", 7, "completed", digest="unrelated-dataset")
    summary = report.summarize(paths, "heldout")
    assert summary["selected_runs"] == {"H05-S01": "4"}
    assert summary["terminal_status_counts"] == {"partial": 1}
    assert summary["development_scenarios_pending"] == 11
    assert summary["heldout_scenarios_pending"] == 17
    assert report.summarize(paths, "development")["selected_runs"] == {"D01-S01": "2"}


def test_resume_preserves_scored_variants_and_failed_stages(tmp_path, monkeypatch):
    case = {"scenario_id": "test", "kind": "unsupported_operational_question",
            "requirement": "", "expected_classification": None, "expected_abstention": True,
            "question": "Did a delivery occur?", "revision": {"required": False}}
    bundle = {"bundle_id": "fixture", "split": "heldout", "policy": "Keep receipts.",
              "contract": "Keep receipts.", "scenarios": [case]}
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({"dataset_id": "test", "label_status": "fictional", "bundles": [bundle]}))
    monkeypatch.setattr(evaluator, "DATASET", dataset)
    saved_failure = {"valid": False, "error": "schema_or_evidence_mismatch", "elapsed_s": 1}
    record = {"run_id": "abc", "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
              "scenario_id": "test", "split": "heldout", "profile": "hybrid", "status": "running",
              "started_at_unix": 1, "variants": {
                  "five_model": {"stages": {"extractor": saved_failure}, "wall_s": 3.0},
                  "single_model_baseline": {"stages": {}, "wall_s": 2.0, "score": {"saved": True}}}}
    path = tmp_path / "eval-v1-abc.json"
    path.write_text(json.dumps(record))
    called = []

    class FixtureRunner:
        def __init__(self, *args):
            pass

        def call(self, role, *args, **kwargs):
            called.append(role)
            return {"valid": True, "elapsed_s": 0.1, "parsed": {"insufficient": True}}

    monkeypatch.setattr(evaluator, "Runner", FixtureRunner)
    options = argparse.Namespace(output_dir=tmp_path, profile="hybrid", allow_groq_free=False,
                                 final_heldout=True, scenario_id="test")
    assert evaluator.run_case(options) == 2
    assert called == ["explainer", "extractor", "explainer"]
    saved = json.loads(path.read_text())
    assert saved["variants"]["five_model"]["stages"]["extractor"] == saved_failure
    assert saved["variants"]["single_model_baseline"] == record["variants"]["single_model_baseline"]
    assert saved["variants"]["five_model"]["wall_s"] >= 3
    assert evaluator.run_case(options) == 0
    assert len(called) == 3
