"""Two synthetic development examples using real local llama3.2:3b; no benchmark claims.

Run from the repository root: python scripts/audit_smoke.py
All data is temporary; output contains actual outcomes, failures and call timings.
"""
import json
import os
from pathlib import Path
import sys
import tempfile


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory(prefix="policyguard_audit_smoke_", ignore_cleanup_errors=True) as directory:
        for key, relative in {"CHROMA_DIR": "chroma", "CHECKPOINT_DB": "checkpoints.db", "KG_FILE": "graph.json",
            "LOG_DIR": "logs", "REPORTS_DIR": "reports", "POLICYGUARD_DATA_DIR": "evidence"}.items():
            os.environ[key] = str(Path(directory) / relative)
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", LLM_PROVIDER="ollama",
                          OLLAMA_MODEL="llama3.2:3b", ANONYMIZED_TELEMETRY="False")
        from rag.document_ingestor import get_ingestor
        from rag.reference_catalog import load_catalog
        from domain.audit import AuditInput
        from auditing.service import run_audit
        results = []
        # These are development probes, not held-out or human-verified labels.
        cases = [("explicit_retention", "We retain customer personal data for one year after the account is closed."),
                 ("ambiguous_retention", "We retain customer personal data for as long as needed. No retention criteria are specified in this notice.")]
        for name, text in cases:
            print(f"Running {name}", flush=True)
            document = get_ingestor().ingest_document(text.encode(), name + ".txt", "txt")
            record = run_audit(AuditInput(document_version_id=document.version_id,
                framework_version_id=load_catalog().version_id, requirement_ids=["GDPR-13-2-a"]))
            # Includes raw outputs and exact evidence for inspecting unsuccessful runs.
            results.append({"case": name, "record": record})
            print(json.dumps({"case": name, "status": record["status"], "verification": record["verification_state"],
                "categories": [f["category"] for f in record["findings"]], "errors": record["errors"],
                "llm_calls": record["llm_calls"], "latency_ms": record["latency_ms"]}), flush=True)
        print("FULL_RESULTS=" + json.dumps(results, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
