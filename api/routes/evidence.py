"""Phase 1 evidence workspace endpoints; no model-generated audit judgments."""
from fastapi import APIRouter, HTTPException
from api.schemas import EvidenceSearchRequest
from domain.evidence import Citation, EvidenceError
from rag.reference_catalog import load_catalog
from rag.evidence_service import search_evidence, validate_citation

router = APIRouter(prefix="/api/v1", tags=["Evidence"])


@router.get("/frameworks")
def frameworks():
    catalog = load_catalog()
    return [{"framework_id": catalog.framework_id, "version_id": catalog.version_id,
             "title": catalog.title, "requirements": len(catalog.requirements),
             "source_url": catalog.source_url, "human_review_status": "pending",
             "limitations": catalog.limitations}]


@router.get("/frameworks/{framework_id}")
def framework(framework_id: str):
    catalog = load_catalog()
    if catalog.framework_id != framework_id:
        raise HTTPException(404, "Unknown framework")
    return catalog.model_dump()


@router.post("/evidence/search")
def retrieve(request: EvidenceSearchRequest):
    try:
        return search_evidence(**request.model_dump())
    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Evidence retrieval unavailable; check the local embedding model and storage") from exc


@router.post("/evidence/validate")
def validate(request: Citation):
    try:
        return validate_citation(request)
    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc
