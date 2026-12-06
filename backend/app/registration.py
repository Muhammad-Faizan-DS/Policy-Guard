"""Private registration evidence; upload and manual review never verify a registry."""
import hashlib
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import APIRouter, Request, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from . import security as sec
from .models import RegistrationEvidence
from .queue import QueueError

router = APIRouter(prefix="/api/v1/organizations")
LIMIT = 5 * 1024 * 1024


@router.post("/{organization_id}/registration-evidence", status_code=201)
async def upload(organization_id: UUID, request: Request, filename: str = Query(max_length=200)):
    org_id = str(organization_id)
    with sec.access(request, write=True) as (session, user, _):
        sec.member(session, user.id, org_id, admin=True)
    if any(c in filename for c in ("/", "\\", "\x00")) or filename in {"", ".", ".."}:
        raise QueueError("invalid_filename", 422)
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > LIMIT:
            raise QueueError("evidence_exceeds_5mb", 413)
        data.extend(block)
    extension = Path(filename).suffix.lower()
    valid = (extension == ".pdf" and data.startswith(b"%PDF-")) or (extension == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n")) or (extension in {".jpg", ".jpeg"} and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"))
    if extension == ".txt":
        try:
            valid = bool(data.decode("utf-8").strip()) and b"\0" not in data
        except UnicodeDecodeError:
            valid = False
    if not valid:
        raise QueueError("unsupported_or_invalid_evidence", 422)
    digest = hashlib.sha256(data).hexdigest()
    settings = request.app.state.settings
    path = None
    created = False
    try:
        # Reauthorize after receiving bytes; revocation while uploading takes effect.
        with sec.access(request, write=True) as (session, user, _):
            sec.member(session, user.id, org_id, admin=True)
            existing = session.scalar(select(RegistrationEvidence).where(RegistrationEvidence.organization_id == org_id,
                RegistrationEvidence.sha256 == digest))
            if existing:
                return {"id": existing.id, "status": existing.status, "sha256": existing.sha256}
            evidence_id = str(uuid4())
            relative = Path("registration") / org_id / (evidence_id + extension)
            path = settings.data_dir / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                created = True
                handle.write(data)
            evidence = RegistrationEvidence(id=evidence_id, organization_id=org_id,
                relative_path=relative.as_posix(), sha256=digest, status="pending_review")
            session.add(evidence)
            return {"id": evidence.id, "status": evidence.status, "sha256": digest}
    except BaseException:
        # Only this request's newly-created file, never a supplied/existing path.
        if created and path and path.is_file():
            path.unlink()
        raise


@router.get("/{organization_id}/registration-evidence/{evidence_id}/original")
def original(organization_id: UUID, evidence_id: UUID, request: Request):
    with sec.access(request) as (session, user, _):
        sec.member(session, user.id, str(organization_id), admin=True)
        evidence = session.get(RegistrationEvidence, str(evidence_id))
        if not evidence or evidence.organization_id != str(organization_id):
            raise QueueError("not_found", 404)
        root = (request.app.state.settings.data_dir / "registration").resolve()
        path = (request.app.state.settings.data_dir / evidence.relative_path).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise QueueError("evidence_file_unavailable", 409)
        if hashlib.sha256(path.read_bytes()).hexdigest() != evidence.sha256:
            raise QueueError("evidence_integrity_failure", 409)
        return FileResponse(path, filename="registration-evidence" + path.suffix, media_type="application/octet-stream")


@router.post("/{organization_id}/registration-evidence/{evidence_id}/review")
def review(organization_id: UUID, evidence_id: UUID, request: Request):
    with sec.access(request, write=True) as (session, user, _):
        sec.member(session, user.id, str(organization_id), admin=True)
        evidence = session.get(RegistrationEvidence, str(evidence_id))
        if not evidence or evidence.organization_id != str(organization_id):
            raise QueueError("not_found", 404)
        evidence.status = "evidence_reviewed"
        return {"id": evidence.id, "status": evidence.status, "notice": "Manual evidence review only; not government verification."}
