"""Versioned ingestion; legacy integer-returning entry points remain supported."""
from datetime import datetime, timezone
from pathlib import Path
from config import CHUNK_SIZE, CHUNK_OVERLAP, POLICYGUARD_DATA_DIR, MAX_UPLOAD_BYTES
from domain.evidence import DocumentVersion, EvidenceSpan, EvidenceError, IngestionResult
from storage.evidence import EvidenceRepository, digest
from rag.extraction import extract, EXTRACTION_VERSION
from rag.evidence_index import EvidenceIndex


class DocumentIngestor:
    def __init__(self, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP,
                 chroma_dir=None, data_dir=None, embedder=None):
        if chunk_size < 32 or not 0 <= chunk_overlap < chunk_size:
            raise ValueError("Chunk size must be >=32 and overlap smaller than size")
        self._chunk_size, self._chunk_overlap = chunk_size, chunk_overlap
        self.profile = f"{EXTRACTION_VERSION}:recursive-v1:{chunk_size}:{chunk_overlap}"
        root = data_dir or (Path(chroma_dir) / "policyguard" if chroma_dir else POLICYGUARD_DATA_DIR)
        self.repository = EvidenceRepository(root)
        self.index = EvidenceIndex(self.repository, "documents", self.profile, embedder)

    def _detect_doc_type(self, filename):
        kind = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".text": "txt"}.get(Path(filename).suffix.lower())
        if not kind:
            raise EvidenceError("Unsupported file type; use PDF, DOCX or UTF-8 TXT")
        return kind

    def ingest_file(self, file_path: str) -> int:
        path = Path(file_path)
        with path.open("rb") as stream:
            data = stream.read(MAX_UPLOAD_BYTES + 1)
        return self.ingest_bytes(data, path.name, self._detect_doc_type(path.name))

    def ingest_bytes(self, content: bytes, filename: str, doc_type: str) -> int:
        """Compatibility adapter; use ingest_document for version identities."""
        return self.ingest_document(content, filename, doc_type).chunks_indexed

    def ingest_document(self, content: bytes, filename: str, doc_type: str,
                        document_id: str | None = None, parent_version_id: str | None = None) -> IngestionResult:
        blocks, warnings = extract(content, filename, doc_type)
        content_hash = digest(content)
        if parent_version_id and not document_id:
            raise EvidenceError("A parent version requires its document_id")
        if document_id:
            prior = self.repository.versions(document_id)
            if not prior:
                raise EvidenceError("Unknown document_id; upload without an ID to create a document")
            parent = prior[-1].version_id
            if parent_version_id and parent_version_id != parent:
                raise EvidenceError("Stale parent version; refresh and retry")
        else:
            document_id = "doc_" + content_hash
            prior = self.repository.versions(document_id)
            parent = prior[-1].version_id if prior else None
        version_id = "ver_" + digest(document_id + content_hash + self.profile)
        existing = next((v for v in prior if v.version_id == version_id), None)
        if existing:
            self.repository.original(existing.version_id)
            version = existing
        else:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
            splitter = RecursiveCharacterTextSplitter(chunk_size=self._chunk_size,
                chunk_overlap=self._chunk_overlap, add_start_index=True, strip_whitespace=False,
                separators=["\n\n", "\n", ". ", " ", ""])
            normalized = ""
            spans = []
            for number, (text, location) in enumerate(blocks):
                if number:
                    normalized += "\n\n"
                base = len(normalized)
                normalized += text
                source_id = "src_" + digest(version_id + str(number) + location.model_dump_json())
                for chunk in splitter.create_documents([text]):
                    offset = chunk.metadata["start_index"]
                    value = chunk.page_content
                    if offset < 0 or text[offset:offset+len(value)] != value:
                        raise EvidenceError("Chunk could not be anchored in extracted text")
                    start, end = base + offset, base + offset + len(value)
                    spans.append(EvidenceSpan(source_id=source_id, version_id=version_id,
                        chunk_id="chk_"+digest(source_id+f":{start}:{end}"),
                        start=start, end=end, text=value, location=location))
            version = DocumentVersion(document_id=document_id, version_id=version_id,
                parent_version_id=parent, filename=filename, doc_type=doc_type, content_sha256=content_hash,
                created_at=datetime.now(timezone.utc).isoformat(), extraction_profile=self.profile,
                normalized_text=normalized, spans=spans, warnings=warnings)
            version = self.repository.save(version, content)
        # Preserve the source before indexing; a failed embedding can be retried.
        self.index.ensure([s.model_dump() for s in version.spans])
        return IngestionResult(document_id=version.document_id, version_id=version.version_id,
            parent_version_id=version.parent_version_id, filename=version.filename, doc_type=version.doc_type,
            content_sha256=version.content_sha256, chunks_indexed=len(version.spans),
            duplicate=existing is not None, warnings=version.warnings)

    def list_ingested_documents(self) -> list[dict]:
        latest = {}
        for version in self.repository.versions():
            latest[version.document_id] = version
        return [{"source_file": v.filename, "doc_type": v.doc_type, "chunk_count": len(v.spans),
                 "document_id": v.document_id, "version_id": v.version_id,
                 "index_status": self.index.status(v.spans), "warnings": v.warnings} for v in latest.values()]

    def search(self, query: str, n_results: int = 5, *, version_id: str | None = None) -> list[dict]:
        if not query.strip() or len(query) > 10000 or not 1 <= n_results <= 20:
            raise EvidenceError("Provide a nonempty query up to 10000 characters and 1-20 results")
        if version_id:
            versions = [self.repository.get(version_id)]
        else:
            # Compatibility discovery: latest version only for each document.
            versions = [self.repository.get(d["version_id"]) for d in self.list_ingested_documents()]
        spans = []
        for v in versions:
            for s in v.spans:
                spans.append({**s.model_dump(), "document_id": v.document_id, "source_file": v.filename,
                              "doc_type": v.doc_type, "page_number": s.location.page,
                              "scope": "selected_version" if version_id else "latest_document_discovery"})
        return self.index.search(query, spans, {"versions": [v.version_id for v in versions]}, n_results)


_ingestor = None


def get_ingestor() -> DocumentIngestor:
    global _ingestor
    if _ingestor is None:
        _ingestor = DocumentIngestor()
    return _ingestor
