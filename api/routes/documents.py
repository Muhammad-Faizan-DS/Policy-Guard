"""Bounded uploads and read-only version/original inspection."""
from urllib.parse import quote
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from api.schemas import DocumentUploadResponse
from config import MAX_UPLOAD_BYTES
from domain.evidence import EvidenceError
from rag.document_ingestor import get_ingestor

router = APIRouter(prefix="/api/v1", tags=["Documents"])


@router.post("/documents", response_model=DocumentUploadResponse)
async def upload_document(file: UploadFile = File(...), document_id: str | None = Form(None),
                          parent_version_id: str | None = Form(None)):
    try:
        content = await file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await file.close()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Upload exceeds the 10 MB limit")
    try:
        ingestor = get_ingestor()
        result = await run_in_threadpool(ingestor.ingest_document, content, file.filename or "",
                    ingestor._detect_doc_type(file.filename or ""), document_id, parent_version_id)
    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Document indexing unavailable; check the local embedding model and storage. A preserved upload can be retried.") from exc
    return DocumentUploadResponse(**result.model_dump(),
        message="Existing version reused." if result.duplicate else "Original preserved and version indexed.")


@router.get("/documents")
def list_documents():
    return get_ingestor().list_ingested_documents()


@router.get("/documents/{document_id}/versions")
def versions(document_id: str):
    values = get_ingestor().repository.versions(document_id)
    if not values:
        raise HTTPException(404, "Unknown document")
    return [v.model_dump(exclude={"normalized_text", "spans"}) | {"chunk_count": len(v.spans)} for v in values]


@router.get("/document-versions/{version_id}")
def version(version_id: str):
    try:
        return get_ingestor().repository.get(version_id).model_dump()
    except EvidenceError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/document-versions/{version_id}/original")
def original(version_id: str):
    repo = get_ingestor().repository
    try:
        record = repo.get(version_id)
        content = repo.original(version_id)
    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc
    return Response(content, media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment; filename*=utf-8''" + quote(record.filename, safe="")})
