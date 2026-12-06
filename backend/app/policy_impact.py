"""On-demand analysis against immutable, approved source bundles."""
import time
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from sqlalchemy import func, inspect, select

from . import security
from .audits import bundle
from .business_schemas import Input
from .ingestion import source_access, stored_path
from .models import (Approval, ApprovalRequest, Contract, ContractVersion, Document, DocumentVersion,
                     Organization, PolicyImpactAnalysis, SourceSection, VersionSource)
from .policy_comparison import assess, changes, clauses, supporting_clauses
from .queue import QueueError

router = APIRouter(prefix="/api/v1/policy-impact")


class Comparison(Input):
    request_id: UUID
    old_id: UUID
    new_id: UUID


def check_schema(session):
    if not inspect(session.connection()).has_table(PolicyImpactAnalysis.__tablename__):
        raise QueueError("policy_impact_requires_database_upgrade", 409)


def policy_pair(session, user_id, old_id, new_id):
    doc, old = source_access(session, user_id, old_id)
    new_doc, new = source_access(session, user_id, new_id)
    security.contract_access(session, user_id, doc.contract_id, write=True, active=True)
    if doc.kind != "policy" or new_doc.id != doc.id or old.version >= new.version:
        raise QueueError("select_older_and_newer_versions_of_one_policy", 422)
    if old.index_state != "ready" or new.index_state != "ready":
        raise QueueError("policy_versions_must_be_indexed", 409)
    return doc, old, new


def passages(session, version):
    sections = session.scalars(select(SourceSection).where(
        SourceSection.document_version_id == version.id).order_by(SourceSection.ordinal))
    return clauses(sections)


def evidence(version, clause):
    return {"version_id": version.id, "filename": version.filename, "version": version.version,
            "section": clause.section if clause else None, "text": clause.text if clause else ""}


def eligible(session, user_id, doc, old):
    approved = (select(ApprovalRequest.contract_version_id).join(Approval)
                .join(ContractVersion, ContractVersion.id == ApprovalRequest.contract_version_id)
                .where(Approval.expected_content_hash == ContractVersion.content_hash)
                .group_by(ApprovalRequest.contract_version_id)
                .having(func.count(func.distinct(ApprovalRequest.party_id)) == 2))
    return session.scalars(select(ContractVersion).join(VersionSource,
        VersionSource.contract_version_id == ContractVersion.id)
        .join(DocumentVersion, VersionSource.document_version_id == DocumentVersion.id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(ContractVersion.contract_id.in_(security.visible_contract_ids(session, user_id)),
               ContractVersion.state.in_(["approved", "superseded"]), ContractVersion.id.in_(approved),
               Document.kind == "policy", Document.owner_organization_id == doc.owner_organization_id,
               Document.contract_id == ContractVersion.contract_id, DocumentVersion.sha256 == old.sha256,
               Document.visibility == "shared").distinct().order_by(ContractVersion.contract_id, ContractVersion.version))


def accessible_bundle(session, user_id, version_id):
    try:
        return bundle(session, user_id, version_id, write=True)
    except QueueError as error:
        if error.status in (403, 404) or error.code == "counterparty_acceptance_required":
            return None
        raise


def build(session, user_id, doc, old, new, settings):
    for version in (old, new):
        stored_path(settings, version)
    before, after = passages(session, old), passages(session, new)
    if not before or not after:
        raise QueueError("policy_text_unavailable", 409)
    edits = changes(before, after)
    differences = [{"before": [evidence(old, c) for c in prior],
                    "after": evidence(new, current) if current else None} for prior, current in edits]
    rows = []
    for version in eligible(session, user_id, doc, old):
        visible = accessible_bundle(session, user_id, version.id)
        if visible is None:
            continue
        sources = visible[1]
        matched = next(s for d, s in sources if d.kind == "policy" and
                       d.owner_organization_id == doc.owner_organization_id and s.sha256 == old.sha256)
        draft = next(s for d, s in sources if d.kind == "contract")
        stored_path(settings, matched)
        stored_path(settings, draft)
        contract_text = passages(session, draft)
        assessments = []
        for index, (previous, current) in enumerate(edits):
            status, reason, clause = assess(current, contract_text, after)
            cited = [clause] if clause else []
            if status == "Insufficient evidence":
                requirements = [current] if current else previous
                cited = list(dict.fromkeys(c for req in requirements
                             for c in supporting_clauses(req, contract_text, clause)))
                if not current:
                    reason = "The new policy removed this wording. Review the retained agreement obligation in context."
            assessments.append({"change": index, "status": status, "reason": reason,
                                "clause": evidence(draft, clause),
                                "clauses": [evidence(draft, c) for c in cited]})
        rows.append({"agreement_id": version.contract_id, "agreement": session.get(Contract, version.contract_id).title,
                     "version_id": version.id, "version": version.version, "matched_policy": evidence(matched, None),
                     "assessments": assessments})
    return {"owner": session.get(Organization, doc.owner_organization_id).name,
            "old": evidence(old, None), "new": evidence(new, None), "changes": differences, "agreements": rows}


def read_result(session, user_id, row):
    if not row or row.user_id != user_id:
        raise QueueError("not_found", 404)
    policy_pair(session, user_id, row.old_id, row.new_id)
    if "agreements" not in row.result:
        raise QueueError("analysis_in_progress_retry", 409)
    rows = [r for r in row.result["agreements"] if accessible_bundle(session, user_id, r["version_id"])]
    return {**row.result, "agreements": rows, "id": row.id}


@router.get("/{analysis_id}")
def result(analysis_id: UUID, request: Request):
    with security.access(request) as (session, user, _):
        check_schema(session)
        return read_result(session, user.id, session.get(PolicyImpactAnalysis, str(analysis_id)))


@router.post("")
def analyze(data: Comparison, request: Request):
    key, old_id, new_id = map(str, (data.request_id, data.old_id, data.new_id))
    lease = str(uuid4())
    completed = False
    # Claim this submission atomically. Portfolio reads run outside the SQLite writer lock.
    with security.access(request, write=True) as (session, user, _):
        check_schema(session)
        policy_pair(session, user.id, old_id, new_id)
        row = session.get(PolicyImpactAnalysis, key)
        if row:
            if row.user_id != user.id:
                raise QueueError("not_found", 404)
            if (row.old_id, row.new_id) != (old_id, new_id):
                raise QueueError("idempotency_conflict", 409)
            if "agreements" in row.result:
                completed = True
            elif time.time() - row.result.get("started", 0) < 300:
                raise QueueError("analysis_in_progress_retry", 409)
        else:
            row = PolicyImpactAnalysis(id=key, user_id=user.id, old_id=old_id, new_id=new_id)
            session.add(row)
        if not completed:
            row.result = {"lease": lease, "started": time.time()}
    if completed:
        return result(data.request_id, request)
    try:
        with security.access(request) as (session, user, _):
            pair = policy_pair(session, user.id, old_id, new_id)
            report = build(session, user.id, *pair, request.app.state.settings)
        with security.access(request, write=True) as (session, user, _):
            row = session.get(PolicyImpactAnalysis, key)
            if row.result.get("lease") != lease:
                raise QueueError("analysis_in_progress_retry", 409)
            row.result = report
        return result(data.request_id, request)
    except Exception:
        from .db import write_transaction
        with write_transaction(request.app.state.engine) as session:
            row = session.get(PolicyImpactAnalysis, key)
            if row and row.result.get("lease") == lease:
                session.delete(row)
        raise
