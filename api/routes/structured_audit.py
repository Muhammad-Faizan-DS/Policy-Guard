"""Version-bound audit and explicit review API; synchronous work runs in FastAPI's pool."""
from fastapi import APIRouter, HTTPException
from domain.audit import AuditInput, AuditReview
from domain.evidence import EvidenceError
from auditing import service

router = APIRouter(prefix="/api/v1", tags=["Document audits"])


@router.post("/audits")
def create_audit(request: AuditInput):
    try:
        return service.run_audit(request)
    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/audits")
def list_audits(document_version_id: str):
    return service.repository().list(document_version_id)


@router.get("/audits/{audit_id}")
def get_audit(audit_id: str):
    try:
        return service.repository().get(audit_id)
    except EvidenceError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/audits/{audit_id}/review")
def review_audit(audit_id: str, request: AuditReview):
    try:
        return service.repository().review(audit_id, request)
    except EvidenceError as exc:
        raise HTTPException(409, str(exc)) from exc
