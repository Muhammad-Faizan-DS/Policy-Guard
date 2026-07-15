"""
Document upload and listing endpoints for the Compliance Audit Agent API.

Accepts PDF, DOCX, and TXT files, ingests them into a dedicated ChromaDB
collection via the document ingestor pipeline, and provides a listing of
all previously ingested documents.
"""

import logging
import os

from fastapi import APIRouter, File, HTTPException, UploadFile

from api.schemas import DocumentUploadResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Documents"])

# Allowed MIME types mapped to document types
_ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".text": "txt",
}


@router.post("/documents", response_model=DocumentUploadResponse)
async def upload_document(file: UploadFile = File(...)) -> DocumentUploadResponse:
    """Upload and ingest a compliance document.

    Accepts **PDF**, **DOCX**, or **TXT** files. The document is chunked
    and indexed into the ``uploaded_documents`` ChromaDB collection for
    RAG retrieval.

    Parameters
    ----------
    file : UploadFile
        The uploaded file (multipart/form-data).

    Returns
    -------
    DocumentUploadResponse
        Confirmation with the number of chunks indexed.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '{ext}'. "
                f"Allowed: {list(_ALLOWED_EXTENSIONS.keys())}"
            ),
        )

    doc_type = _ALLOWED_EXTENSIONS[ext]

    try:
        content = await file.read()
    except Exception as exc:
        logger.error("Failed to read uploaded file '%s': %s", file.filename, exc)
        raise HTTPException(status_code=400, detail=f"Failed to read file: {exc}")

    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        from rag.document_ingestor import get_ingestor

        ingestor = get_ingestor()
        chunks_indexed = ingestor.ingest_bytes(
            content=content,
            filename=file.filename,
            doc_type=doc_type,
        )
    except ImportError as exc:
        logger.error("Missing dependency for document ingestion: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Document ingestion dependency missing: {exc}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("Document ingestion failed for '%s': %s", file.filename, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Ingestion error: {exc}",
        )

    logger.info(
        "Ingested document '%s' (%s) → %d chunks.",
        file.filename,
        doc_type,
        chunks_indexed,
    )

    return DocumentUploadResponse(
        filename=file.filename,
        chunks_indexed=chunks_indexed,
        doc_type=doc_type,
        message=f"Successfully ingested '{file.filename}' ({chunks_indexed} chunks indexed).",
    )


@router.get("/documents")
async def list_documents() -> list[dict]:
    """List all previously ingested documents.

    Returns a summary of each document including source filename,
    document type, and the number of chunks stored in ChromaDB.

    Returns
    -------
    list[dict]
        Each dict has keys: ``source_file``, ``doc_type``, ``chunk_count``.
    """
    try:
        from rag.document_ingestor import get_ingestor

        ingestor = get_ingestor()
        documents = ingestor.list_ingested_documents()
    except Exception as exc:
        logger.error("Failed to list ingested documents: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list documents: {exc}",
        )

    return documents
