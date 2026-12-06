"""Immutable originals, version metadata and derived caches, all local."""
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import contextmanager
from domain.evidence import Citation, DocumentVersion, EvidenceError


def digest(value: str | bytes) -> str:
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


class EvidenceRepository:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.originals = self.root / "originals"
        self.originals.mkdir(exist_ok=True)
        self.db_path = self.root / "documents.sqlite3"
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS versions (
                    version_id TEXT PRIMARY KEY, document_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS versions_document ON versions(document_id);
                CREATE TABLE IF NOT EXISTS cache (
                    namespace TEXT NOT NULL, key TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(namespace, key));
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db_path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def _original_path(self, sha: str) -> Path:
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise EvidenceError("Invalid content identity")
        path = (self.originals / sha).resolve()
        if not path.is_relative_to(self.originals.resolve()):
            raise EvidenceError("Original path escapes the archive")
        return path

    def get(self, version_id: str) -> DocumentVersion:
        with self.connect() as db:
            row = db.execute("SELECT payload FROM versions WHERE version_id=?", (version_id,)).fetchone()
        if row is None:
            raise EvidenceError("Unknown document version")
        return DocumentVersion.model_validate_json(row[0])

    def versions(self, document_id: str | None = None) -> list[DocumentVersion]:
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM versions " +
                              ("WHERE document_id=? " if document_id else "") +
                              "ORDER BY rowid", (document_id,) if document_id else ()).fetchall()
        return [DocumentVersion.model_validate_json(row[0]) for row in rows]

    def save(self, version: DocumentVersion, original: bytes) -> DocumentVersion:
        if digest(original) != version.content_sha256:
            raise EvidenceError("Original content hash mismatch")
        for span in version.spans:
            if span.version_id != version.version_id or version.normalized_text[span.start:span.end] != span.text:
                raise EvidenceError("Invalid source span")
        # BEGIN IMMEDIATE serializes parent validation and the archive write.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT payload FROM versions WHERE version_id=?", (version.version_id,)).fetchone()
            if existing:
                return DocumentVersion.model_validate_json(existing[0])
            latest = db.execute("SELECT version_id FROM versions WHERE document_id=? ORDER BY rowid DESC LIMIT 1",
                                (version.document_id,)).fetchone()
            expected = latest[0] if latest else None
            if version.parent_version_id != expected:
                raise EvidenceError("Document changed during upload; refresh its latest version and retry")
            path = self._original_path(version.content_sha256)
            if path.exists():
                if digest(path.read_bytes()) != version.content_sha256:
                    raise EvidenceError("Archived original failed its integrity check")
            else:
                with path.open("xb") as stream:
                    stream.write(original)
            db.execute("INSERT INTO versions VALUES (?,?,?,?)", (version.version_id, version.document_id,
                       version.created_at, version.model_dump_json()))
        return version

    def original(self, version_id: str) -> bytes:
        version = self.get(version_id)
        data = self._original_path(version.content_sha256).read_bytes()
        if digest(data) != version.content_sha256:
            raise EvidenceError("Archived original failed its integrity check")
        return data

    def validate_citation(self, citation: Citation) -> dict:
        version = self.get(citation.version_id)
        span = next((s for s in version.spans if s.chunk_id == citation.chunk_id and s.source_id == citation.source_id), None)
        if span is None or not span.start <= citation.start < citation.end <= span.end:
            raise EvidenceError("Citation does not resolve inside the selected source span")
        if version.normalized_text[citation.start:citation.end] != citation.quote:
            raise EvidenceError("Citation quote does not match the immutable source text")
        return {"valid": True, "document_id": version.document_id, "location": span.location.model_dump(),
                **citation.model_dump()}

    def cache_get(self, namespace: str, key: str):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM cache WHERE namespace=? AND key=?", (namespace, key)).fetchone()
        return json.loads(row[0]) if row else None

    def cache_put(self, namespace: str, key: str, value):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)", (namespace, key, json.dumps(value)))
