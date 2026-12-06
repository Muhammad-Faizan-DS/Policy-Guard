"""Audit snapshots and compare-and-swap review decisions, separate from graph memory."""
import json
from datetime import datetime, timezone
from domain.evidence import EvidenceError


def now():
    return datetime.now(timezone.utc).isoformat()


class AuditRepository:
    def __init__(self, evidence_repository):
        self.repository = evidence_repository
        with self.repository.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS audits (audit_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL)")

    def save(self, record):
        with self.repository.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT revision FROM audits WHERE audit_id=?", (record["audit_id"],)).fetchone()
            revision = old[0] if old else 0
            if revision != record["revision"]:
                raise EvidenceError("Audit changed; reload before updating")
            record["revision"] = revision + 1
            record["updated_at"] = now()
            db.execute("INSERT OR REPLACE INTO audits VALUES (?,?,?)", (record["audit_id"], record["revision"], json.dumps(record)))

    def get(self, audit_id):
        with self.repository.connect() as db:
            row = db.execute("SELECT payload FROM audits WHERE audit_id=?", (audit_id,)).fetchone()
        if row is None:
            raise EvidenceError("Unknown audit")
        return json.loads(row[0])

    def list(self, document_version_id):
        with self.repository.connect() as db:
            rows = db.execute("SELECT payload FROM audits ORDER BY rowid DESC").fetchall()
        return [record for row in rows if (record := json.loads(row[0]))["scope"]["document_version_id"] == document_version_id]

    def review(self, audit_id, request):
        record = self.get(audit_id)
        if record["revision"] != request.expected_revision or record["status"] != "NEEDS_REVIEW":
            raise EvidenceError("Stale or already reviewed audit; reload before deciding")
        if any(record["scope"][key] != getattr(request, key) for key in ("document_version_id", "framework_version_id")):
            raise EvidenceError("Review scope does not match this audit")
        record["review"] = {**request.model_dump(), "decided_at": now()}
        record["status"] = "REVIEWED" if request.decision == "acknowledge" else "REJECTED"
        # Human acknowledgment never upgrades machine validation or fixes model failures.
        self.save(record)
        return record
