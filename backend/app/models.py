"""Versioned business records; SQLite is authoritative for access and evidence."""
import time
import uuid
from sqlalchemy import (Boolean, CheckConstraint, Column, Float, ForeignKey, ForeignKeyConstraint,
                        Integer, JSON, MetaData, String, Text, UniqueConstraint, Index)
from sqlalchemy.orm import DeclarativeBase


def new_id():
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={"ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_N_name)s",
                                         "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s", "pk": "pk_%(table_name)s"})


class Record:
    id = Column(String(36), primary_key=True, default=new_id)
    created_at = Column(Float, nullable=False, default=time.time)


def ref(table, nullable=False):
    return Column(String(36), ForeignKey(table + ".id", ondelete="RESTRICT"), nullable=nullable, index=True)


class User(Record, Base):
    __tablename__ = "users"
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    display_name = Column(String(200), nullable=False)
    active = Column(Boolean, nullable=False, default=True)


class UserSession(Record, Base):
    __tablename__ = "sessions"
    user_id = ref("users")
    token_hash = Column(String(64), unique=True, nullable=False)
    csrf_hash = Column(String(64), nullable=False)
    expires_at = Column(Float, nullable=False)
    revoked_at = Column(Float)


class Organization(Record, Base):
    __tablename__ = "organizations"
    slug = Column(String(100), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    industry = Column(String(80), nullable=False)
    cloud_allowed = Column(Boolean, nullable=False, default=False)


class Membership(Record, Base):
    __tablename__ = "memberships"
    user_id = ref("users")
    organization_id = ref("organizations")
    role = Column(String(30), nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    __table_args__ = (UniqueConstraint("user_id", "organization_id"), CheckConstraint("role IN ('org_admin','reviewer','viewer')", name="role"))


class ProfileVersion(Record, Base):
    __tablename__ = "profile_versions"
    organization_id = ref("organizations")
    version = Column(Integer, nullable=False)
    shared_fields = Column(JSON, nullable=False, default=dict)
    private_fields = Column(JSON, nullable=False, default=dict)
    __table_args__ = (UniqueConstraint("organization_id", "version"), CheckConstraint("version > 0", name="positive_version"))


class Office(Record, Base):
    __tablename__ = "offices"
    organization_id = ref("organizations")
    label = Column(String(100), nullable=False)
    official_address = Column(Text, nullable=False)
    __table_args__ = (UniqueConstraint("organization_id", "label"),)


class Employee(Record, Base):
    __tablename__ = "employees"
    organization_id = ref("organizations")
    user_id = ref("users", True)
    office_id = ref("offices", True)
    name = Column(String(200), nullable=False)
    job_title = Column(String(100), nullable=False)
    shared_fields = Column(JSON, nullable=False, default=dict)
    private_fields = Column(JSON, nullable=False, default=dict)


class RegistrationEvidence(Record, Base):
    __tablename__ = "registration_evidence"
    organization_id = ref("organizations")
    relative_path = Column(Text, nullable=False)
    sha256 = Column(String(64), nullable=False)
    status = Column(String(30), nullable=False, default="pending_review")
    __table_args__ = (CheckConstraint("status IN ('pending_review','evidence_reviewed')", name="status"),)


class Contract(Record, Base):
    __tablename__ = "contracts"
    title = Column(String(200), nullable=False)
    category = Column(String(80), nullable=False)
    avatar_id = Column(String(36), unique=True, nullable=False, default=new_id)
    cloud_allowed = Column(Boolean, nullable=False, default=False)
    project_site = Column(Text, nullable=False, default="", server_default="")


class ContractParty(Record, Base):
    __tablename__ = "contract_parties"
    contract_id = ref("contracts")
    organization_id = ref("organizations")
    side = Column(String(10), nullable=False)
    accepted = Column(Boolean, nullable=False, default=False, server_default="0")
    cloud_allowed = Column(Boolean, nullable=False, default=False, server_default="0")
    __table_args__ = (UniqueConstraint("contract_id", "organization_id"), UniqueConstraint("contract_id", "side"),
                      UniqueConstraint("contract_id", "id"), CheckConstraint("side IN ('a','b')", name="side"))


class Assignment(Record, Base):
    __tablename__ = "assignments"
    party_id = ref("contract_parties")
    user_id = ref("users")
    role = Column(String(40), nullable=False)
    __table_args__ = (UniqueConstraint("party_id", "user_id", "role"),)


class ContractVersion(Record, Base):
    __tablename__ = "contract_versions"
    contract_id = ref("contracts")
    version = Column(Integer, nullable=False)
    state = Column(String(30), nullable=False, default="draft")
    content_hash = Column(String(64), nullable=False)
    relative_path = Column(Text, nullable=False)
    parent_version_id = ref('contract_versions',True)
    carried_finding_ids = Column(JSON,nullable=False,default=list,server_default='[]')
    __table_args__ = (UniqueConstraint("contract_id", "version"), UniqueConstraint("contract_id", "id"),
                      CheckConstraint("version > 0", name="positive_version"),
                      CheckConstraint("state IN ('draft','audit_queued','auditing','review_required','revision_pending','ready_for_approval','approved','superseded')", name="state"))


class Document(Record, Base):
    __tablename__ = "documents"
    contract_id = ref("contracts")
    owner_organization_id = ref("organizations")
    kind = Column(String(30), nullable=False)
    visibility = Column(String(20), nullable=False, default="private")
    cloud_allowed = Column(Boolean, nullable=False, default=False)
    __table_args__ = (CheckConstraint("visibility IN ('private','shared')", name="visibility"),)


class DocumentVersion(Record, Base):
    __tablename__ = "document_versions"
    document_id = ref("documents")
    version = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    original_path = Column(Text, nullable=False)
    media_type = Column(String(100), nullable=False)
    byte_count = Column(Integer, nullable=False)
    parse_state = Column(String(30), nullable=False, default="pending")
    filename = Column(String(200), nullable=False, default="", server_default="")
    parse_error = Column(String(100))
    index_state = Column(String(30), nullable=False, default="pending", server_default="pending")
    parser_version = Column(String(50))
    __table_args__ = (UniqueConstraint("document_id", "version"), CheckConstraint("version > 0 AND byte_count >= 0", name="bounds"))


class PolicyImpactAnalysis(Record, Base):
    __tablename__ = "policy_impact_analyses"
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    old_id = Column(String(36), ForeignKey("document_versions.id"), nullable=False)
    new_id = Column(String(36), ForeignKey("document_versions.id"), nullable=False)
    result = Column(JSON, nullable=False)


class SourceSection(Record, Base):
    __tablename__ = "source_sections"
    document_version_id = ref("document_versions")
    ordinal = Column(Integer, nullable=False)
    location = Column(JSON, nullable=False)
    text = Column(Text, nullable=False)
    inventory_state = Column(String(30), nullable=False, default="not_processed", server_default="not_processed")
    __table_args__ = (UniqueConstraint("document_version_id", "ordinal"),)


class SourceChunk(Record, Base):
    __tablename__ = "source_chunks"
    document_version_id = ref("document_versions")
    ordinal = Column(Integer, nullable=False)
    location = Column(JSON, nullable=False)
    text = Column(Text, nullable=False)
    text_hash = Column(String(64), nullable=False)
    __table_args__ = (UniqueConstraint("document_version_id", "ordinal"),)


class PolicyRequirement(Record, Base):
    __tablename__ = "policy_requirements"
    document_version_id = ref("document_versions")
    source_chunk_id = ref("source_chunks")
    text = Column(Text, nullable=False)
    inventory_state = Column(String(30), nullable=False, default="needs_review")
    audit_run_id = ref("audit_runs", True)


class VersionSource(Record, Base):
    __tablename__ = 'version_sources'
    contract_version_id = ref('contract_versions')
    document_version_id = ref('document_versions')
    __table_args__ = (UniqueConstraint('contract_version_id','document_version_id'),)


class ExtractionSection(Record, Base):
    __tablename__ = 'extraction_sections'
    audit_run_id = ref('audit_runs')
    source_section_id = ref('source_sections')
    state = Column(String(30), nullable=False, default='not_processed')
    reason = Column(Text, nullable=False, default='')
    __table_args__ = (UniqueConstraint('audit_run_id','source_section_id'),)


class ProviderQuota(Base):
    __tablename__ = 'provider_quotas'
    provider = Column(String(40),primary_key=True)
    next_allowed_at = Column(Float,nullable=False,default=0)


class AuditRun(Record, Base):
    __tablename__ = "audit_runs"
    contract_version_id = ref("contract_versions")
    job_id = ref("jobs")
    state = Column(String(30), nullable=False)
    source_hashes = Column(JSON, nullable=False)


class CoverageRow(Record, Base):
    __tablename__ = "coverage_rows"
    audit_run_id = ref("audit_runs")
    requirement_id = ref("policy_requirements")
    processing_state = Column(String(30), nullable=False, default="not_checked")
    searched_scope = Column(JSON, nullable=False, default=dict)
    __table_args__ = (UniqueConstraint("audit_run_id", "requirement_id"), CheckConstraint("processing_state IN ('not_checked','in_progress','checked','needs_review','failed')", name="state"))


class Finding(Record, Base):
    __tablename__ = "findings"
    coverage_row_id = ref("coverage_rows")
    classification = Column(String(30), nullable=False)
    explanation = Column(Text, nullable=False)
    source_ids = Column(JSON, nullable=False)
    __table_args__ = (CheckConstraint("classification IN ('aligned','conflicting','missing','unclear','not_applicable')", name="classification"),)


class CriticCheck(Record, Base):
    __tablename__ = "critic_checks"
    finding_id = ref("findings")
    model_run_id = ref("model_runs")
    judgment = Column(String(20), nullable=False)
    explanation = Column(Text, nullable=False)
    source_ids = Column(JSON, nullable=False)
    __table_args__ = (CheckConstraint("judgment IN ('confirmed','challenged','unresolved')", name="judgment"),)


class Decision(Record, Base):
    __tablename__ = "decisions"
    finding_id = ref("findings")
    contract_version_id = ref("contract_versions")
    user_id = ref("users")
    action = Column(String(30), nullable=False)
    rationale = Column(Text, nullable=False)
    party_id = ref('contract_parties',True)
    source_ids = Column(JSON,nullable=False,default=list,server_default='[]')


class RevisionDraft(Record, Base):
    __tablename__ = "revision_drafts"
    base_version_id = ref("contract_versions")
    proposed_version_id = ref("contract_versions", True)
    job_id = ref("jobs")
    decision_ids = Column(JSON, nullable=False)
    diff = Column(Text, nullable=False)
    state = Column(String(30),nullable=False,default='queued',server_default='queued')
    before_text = Column(Text,nullable=False,default='',server_default='')
    proposed_text = Column(Text,nullable=False,default='',server_default='')
    model_run_ids = Column(JSON,nullable=False,default=list,server_default='[]')
    accepted_by = ref('users',True)


class ApprovalRequest(Record, Base):
    __tablename__ = "approval_requests"
    contract_id = ref("contracts")
    contract_version_id = Column(String(36), nullable=False)
    party_id = Column(String(36), nullable=False)
    authorized_user_id = ref("users")
    __table_args__ = (UniqueConstraint("contract_version_id", "party_id"),
                      ForeignKeyConstraint(["contract_id", "contract_version_id"], ["contract_versions.contract_id", "contract_versions.id"]),
                      ForeignKeyConstraint(["contract_id", "party_id"], ["contract_parties.contract_id", "contract_parties.id"]))


class Approval(Record, Base):
    __tablename__ = "approvals"
    request_id = Column(String(36), ForeignKey("approval_requests.id"), unique=True, nullable=False)
    approver_user_id = ref("users")
    expected_content_hash = Column(String(64), nullable=False)


class ProfileSnapshot(Record, Base):
    __tablename__ = "profile_snapshots"
    approval_id = ref("approvals")
    profile_version_id = ref("profile_versions")
    snapshot = Column(JSON, nullable=False)
    __table_args__ = (UniqueConstraint("approval_id", "profile_version_id"),)


class Job(Record, Base):
    __tablename__ = "jobs"
    contract_id = ref("contracts", True)
    owner_user_id = ref("users", True)
    scope_key = Column(String(100), nullable=False)
    kind = Column(String(50), nullable=False)
    state = Column(String(30), nullable=False, default="queued")
    idempotency_key = Column(String(100), nullable=False)
    input_hash = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False)
    result = Column(JSON)
    priority = Column(Integer, nullable=False, default=0)
    progress = Column(Integer, nullable=False, default=0)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    next_attempt_at = Column(Float, nullable=False, default=0)
    lease_owner = Column(String(36))
    lease_expires_at = Column(Float)
    heartbeat_at = Column(Float)
    cancel_requested = Column(Boolean, nullable=False, default=False)
    last_error = Column(String(100))
    updated_at = Column(Float, nullable=False, default=time.time)
    __table_args__ = (UniqueConstraint("scope_key", "idempotency_key"),
                      CheckConstraint("state IN ('queued','running','waiting_review','waiting_quota','completed','failed','cancelled')", name="state"),
                      CheckConstraint("progress >= 0 AND attempts >= 0 AND max_attempts > 0", name="bounds"),
                      Index("ix_job_claim", "state", "next_attempt_at", "priority"))


class StageCheckpoint(Record, Base):
    __tablename__ = "stage_checkpoints"
    job_id = ref("jobs")
    stage = Column(String(80), nullable=False)
    state = Column(JSON, nullable=False)
    langgraph_thread_id = Column(String(100))
    __table_args__ = (UniqueConstraint("job_id", "stage"),)


class WorkerLease(Base):
    __tablename__ = "worker_leases"
    name = Column(String(40), primary_key=True)
    owner = Column(String(36), nullable=False)
    heartbeat_at = Column(Float, nullable=False)
    expires_at = Column(Float, nullable=False)


class ModelRun(Record, Base):
    __tablename__ = "model_runs"
    job_id = ref("jobs")
    role = Column(String(40), nullable=False)
    provider = Column(String(40), nullable=False)
    requested_model = Column(String(100), nullable=False)
    actual_model = Column(String(100))
    prompt_version = Column(String(50), nullable=False)
    input_hash = Column(String(64), nullable=False)
    source_hashes = Column(JSON, nullable=False)
    output = Column(JSON)
    validation = Column(JSON, nullable=False, default=dict)
    started_at = Column(Float)
    finished_at = Column(Float)
    timing = Column(JSON, nullable=False, default=dict)
    error_code = Column(String(100))


class JobEvent(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = ref("jobs")
    kind = Column(String(60), nullable=False)
    data = Column(JSON, nullable=False)
    created_at = Column(Float, nullable=False, default=time.time)
    __table_args__ = ({"sqlite_autoincrement": True},)


class ChatThread(Record, Base):
    __tablename__ = "chat_threads"
    contract_id = ref("contracts")
    contract_version_id = ref("contract_versions")
    user_id = ref("users")
    scope_fingerprint = Column(String(64),nullable=False,server_default='',default='')


class ChatMessage(Record, Base):
    __tablename__ = "chat_messages"
    thread_id = ref("chat_threads")
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    citations = Column(JSON, nullable=False, default=list)
    job_id = ref("jobs", True)
    answer_metadata = Column(JSON,nullable=False,server_default='{}',default=dict)


class AtRiskConfig(Record, Base):
    """One editable configuration per organization for the At-Risk Students agent."""
    __tablename__ = "ar_configs"
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="RESTRICT"), unique=True, nullable=False)
    config = Column(JSON, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    updated_by = ref("users", True)
    updated_at = Column(Float, nullable=False, default=time.time)


class AtRiskRun(Record, Base):
    """One check of the portal: login, collect, classify, draft (and maybe send) per reason."""
    __tablename__ = "ar_runs"
    organization_id = ref("organizations")
    job_id = ref("jobs")
    requested_by = ref("users")
    trigger = Column(String(20), nullable=False)
    run_date = Column(String(10), nullable=False)
    message = Column(Text, nullable=False, default="", server_default="")
    state = Column(String(20), nullable=False, default="queued")
    config_snapshot = Column(JSON, nullable=False)
    counts = Column(JSON, nullable=False, default=dict)
    issues = Column(JSON, nullable=False, default=list)
    report = Column(Text, nullable=False, default="", server_default="")
    report_delivery = Column(JSON, nullable=False, default=dict)
    error = Column(String(100))
    started_at = Column(Float)
    finished_at = Column(Float)
    __table_args__ = (CheckConstraint("trigger IN ('manual','message','schedule')", name="trigger"),
                      CheckConstraint("state IN ('queued','running','completed','failed','cancelled')", name="state"))


class AtRiskCase(Record, Base):
    """One at-risk student for one reason in one run, with its email draft and delivery record."""
    __tablename__ = "ar_cases"
    organization_id = ref("organizations")
    run_id = ref("ar_runs")
    student_ref = Column(String(64), nullable=False)
    student_name = Column(String(200), nullable=False)
    student_email = Column(String(254), nullable=False, default="", server_default="")
    reason = Column(String(20), nullable=False)
    level = Column(String(10), nullable=False)
    figures = Column(JSON, nullable=False, default=dict)
    account_label = Column(String(100), nullable=False, default="", server_default="")
    sender_email = Column(String(254), nullable=False, default="", server_default="")
    subject = Column(String(200), nullable=False, default="", server_default="")
    body = Column(Text, nullable=False, default="", server_default="")
    draft_source = Column(String(20), nullable=False, default="none", server_default="none")
    state = Column(String(20), nullable=False)
    skip_reason = Column(String(60))
    review_note = Column(Text, nullable=False, default="", server_default="")
    edited = Column(Boolean, nullable=False, default=False, server_default="0")
    reviewed_by = ref("users", True)
    reviewed_at = Column(Float)
    sent_at = Column(Float)
    delivery = Column(JSON, nullable=False, default=dict)
    updated_at = Column(Float, nullable=False, default=time.time)
    __table_args__ = (UniqueConstraint("run_id", "student_ref", "reason"),
                      CheckConstraint("reason IN ('behaviour','attendance','cgpa')", name="reason"),
                      CheckConstraint("level IN ('high','medium','low')", name="level"),
                      CheckConstraint("state IN ('pending_review','approved','sending','sent','failed','rejected','skipped')", name="state"),
                      Index("ix_ar_case_student", "organization_id", "student_ref", "reason"))


class CacheEntry(Record, Base):
    __tablename__ = "cache_entries"
    contract_id = ref("contracts")
    contract_version_id = ref("contract_versions")
    cache_key = Column(String(64), unique=True, nullable=False)
    scope_fingerprint = Column(String(64), nullable=False)
    source_hashes = Column(JSON, nullable=False)
    value = Column(JSON, nullable=False)
    expires_at = Column(Float, nullable=False)
