"""Run workflow: for each reason log in, collect, classify, draft, (send), record; then report.

Runs as the ``at_risk.run`` job on the existing leased worker. Safety rules:
* fixed rules decide reason and level;
* nothing is sent while review mode is on;
* missing or unclear data is never emailed, it is flagged in the report;
* the same student is not emailed again for the same reason within the cool-down;
* a failed login or portal read stops the run and is reported to Madam.
"""
from datetime import date, datetime, timedelta
import hashlib
import json
import re
import threading
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import queue
from ..db import write_transaction
from ..models import AtRiskCase, AtRiskConfig, AtRiskRun, Job, Membership, Organization, User
from . import REASONS
from .config import AtRiskConfigData
from .drafting import Drafter
from .mailer import MailError, Mailer
from .portal import PortalError, open_portal
from .rules import classify, read_student, template_values

KIND = "at_risk.run"
OPEN_STATES = ("pending_review", "approved", "sending")
REVIEWER_ROLES = ("org_admin", "reviewer")


def scope(org_id):
    return "at-risk:" + org_id


def load_config(session, org_id) -> tuple[AtRiskConfigData, AtRiskConfig | None]:
    row = session.scalar(select(AtRiskConfig).where(AtRiskConfig.organization_id == org_id))
    return (AtRiskConfigData.model_validate(row.config) if row else AtRiskConfigData()), row


def role(session, user_id, org_id):
    return session.scalar(select(Membership.role).where(Membership.user_id == user_id,
        Membership.organization_id == org_id, Membership.active.is_(True)))


def expected_count(message: str):
    match = re.search(r"(\d{1,4})\s+(?:students?|learners?)", message or "", re.I)
    return int(match.group(1)) if match else None


def enqueue(session, org_id, user_id, trigger, message, key, run_date):
    """Create (or return the existing) run. Only one queued/running run per organization."""
    existing_job = session.scalar(select(Job).where(Job.scope_key == scope(org_id), Job.idempotency_key == key))
    if existing_job:
        return session.scalar(select(AtRiskRun).where(AtRiskRun.job_id == existing_job.id)), False
    active = session.scalar(select(AtRiskRun).where(AtRiskRun.organization_id == org_id,
        AtRiskRun.state.in_(("queued", "running"))))
    if active:
        raise queue.QueueError("run_already_in_progress", 409)
    config, _ = load_config(session, org_id)
    payload = {"organization_id": org_id, "trigger": trigger, "run_date": run_date}
    job = Job(scope_key=scope(org_id), kind=KIND, owner_user_id=user_id, payload=payload, max_attempts=2,
              input_hash=hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(), idempotency_key=key)
    session.add(job)
    session.flush()
    run = AtRiskRun(organization_id=org_id, job_id=job.id, requested_by=user_id, trigger=trigger, run_date=run_date,
                    message=(message or "")[:4000], state="queued", config_snapshot=config.model_dump(mode="json"),
                    counts={}, issues=[], report_delivery={})
    session.add(run)
    session.flush()
    job.payload = {**payload, "run_id": run.id}
    queue.emit(session, job, "queued", {"run_id": run.id, "trigger": trigger})
    return run, True


def schedule_due(engine, now: datetime | None = None):
    """Called by the idle worker. Enqueues at most one scheduled run per organization per day."""
    now = now or datetime.now()
    today = now.date().isoformat()
    created = []
    with write_transaction(engine) as session:
        for row in session.scalars(select(AtRiskConfig)):
            try:
                config = AtRiskConfigData.model_validate(row.config)
            except ValueError:
                continue
            if not config.schedule.enabled or now.strftime("%H:%M") < config.schedule.time or not row.updated_by:
                continue
            if session.scalar(select(AtRiskRun.id).where(AtRiskRun.organization_id == row.organization_id,
                    AtRiskRun.trigger == "schedule", AtRiskRun.run_date == today)):
                continue
            if role(session, row.updated_by, row.organization_id) != "org_admin":
                continue
            if session.scalar(select(AtRiskRun.id).where(AtRiskRun.organization_id == row.organization_id,
                    AtRiskRun.state.in_(("queued", "running")))):
                continue
            run, _ = enqueue(session, row.organization_id, row.updated_by, "schedule", "", "schedule:" + today, today)
            created.append(run.id)
    return created


def recent_duplicate(session, org_id, student_ref, reason, cooldown_days, now, exclude_id=None):
    """Return a skip reason when this student already has an open or recently sent email for this reason."""
    query = select(AtRiskCase).where(AtRiskCase.organization_id == org_id, AtRiskCase.student_ref == student_ref,
                                     AtRiskCase.reason == reason)
    if exclude_id:
        query = query.where(AtRiskCase.id != exclude_id)
    for case in session.scalars(query):
        if case.state in OPEN_STATES:
            return "already_awaiting_review" if case.state != "sending" else "already_sending"
        if case.state == "sent" and case.sent_at and case.sent_at >= now - cooldown_days * 86400:
            return "sent_within_cooldown"
    return None


def _fenced(session, owner, job_id):
    from ..ingestion import fenced
    return fenced(session, owner, job_id)


def run_job(engine, settings, owner, job_id, adapters=None, today: date | None = None):
    done = threading.Event()

    def heartbeat():
        while not done.wait(max(0.5, settings.lease_seconds / 3)):
            if not queue.heartbeat(engine, owner, job_id, settings.lease_seconds):
                return
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        _run(engine, settings, owner, job_id, adapters, today or date.today())
    except queue.QueueError:
        pass  # lease lost: another worker will recover the job
    finally:
        done.set()
        thread.join(timeout=2)


def _run(engine, settings, owner, job_id, adapters, today):
    with write_transaction(engine) as session:
        job = _fenced(session, owner, job_id)
        run = session.get(AtRiskRun, job.payload["run_id"])
        org_id = run.organization_id
        if job.cancel_requested:
            run.state, run.finished_at = "cancelled", time.time()
            job.state, job.lease_owner, job.lease_expires_at = "cancelled", None, None
            queue.emit(session, job, "cancelled")
            return
        if role(session, run.requested_by, org_id) != "org_admin":
            return _finish(session, job, run, "failed", "access_revoked", {}, [], settings, None)
        run.state, run.started_at = "running", run.started_at or time.time()
        config = AtRiskConfigData.model_validate(run.config_snapshot)
        run_id = run.id
        queue.emit(session, job, "at_risk_started", {"run_id": run_id})
    drafter = Drafter(settings, config, adapters)
    mailer = Mailer(settings, config)
    portal = open_portal(config, today)
    counts = {r: {"found": 0, "drafted": 0, "sent": 0, "skipped": 0, "failed": 0, "awaiting_review": 0} for r in REASONS}
    issues, error = [], None
    for reason in REASONS:
        account = config.accounts[reason]
        try:
            portal.login(reason, account)
            records = portal.students()
        except PortalError as failure:
            error = failure.code
            issues.append({"reason": reason, "student_ref": "", "student_name": "", "issue": failure.code,
                           "account": account.label})
            break
        finally:
            pass
        try:
            _process_reason(engine, settings, owner, job_id, run_id, org_id, reason, records, config, drafter, mailer,
                            today, counts[reason], issues)
        finally:
            portal.logout()
        with write_transaction(engine) as session:
            job = _fenced(session, owner, job_id)
            job.progress = REASONS.index(reason) + 1
            queue.emit(session, job, "reason_completed", {"reason": reason, **counts[reason]})
    pending_report = None
    with write_transaction(engine) as session:
        job = _fenced(session, owner, job_id)
        run = session.get(AtRiskRun, run_id)
        pending_report = _finish(session, job, run, "failed" if error else "completed", error, counts, issues,
                                 settings, config, mailer=mailer, deliver=True)
    if pending_report:
        deliver_report(engine, *pending_report)


def _process_reason(engine, settings, owner, job_id, run_id, org_id, reason, records, config, drafter, mailer,
                    today, counts, issues):
    seen = set()
    for raw in records:
        student, raw_issues = read_student(raw)
        if not student:
            if reason == REASONS[0]:
                issues.append({"reason": "", "student_ref": str(raw.get("student_id", ""))[:64] if isinstance(raw, dict) else "",
                               "student_name": "", "issue": raw_issues[0]})
            continue
        if student.student_id in seen:
            if reason == REASONS[0]:
                issues.append({"reason": "", "student_ref": student.student_id, "student_name": student.name,
                               "issue": "duplicate_student_record"})
            continue
        seen.add(student.student_id)
        outcome = classify(student, reason, config.rules, today)
        if outcome.issue:
            issues.append({"reason": reason, "student_ref": student.student_id, "student_name": student.name,
                           "issue": outcome.issue})
            continue
        if not outcome.level:
            continue
        counts["found"] += 1
        account = config.accounts[reason]
        now = time.time()
        with write_transaction(engine) as session:
            _fenced(session, owner, job_id)
            existing = session.scalar(select(AtRiskCase).where(AtRiskCase.run_id == run_id,
                AtRiskCase.student_ref == student.student_id, AtRiskCase.reason == reason))
            if existing:  # resumed after a worker restart
                _count(counts, existing.state)
                continue
            skip = None if student.email else ("missing_email" if "email_missing" in student.raw_issues else "email_unclear")
            skip = skip or recent_duplicate(session, org_id, student.student_id, reason, config.cooldown_days, now)
            base = dict(organization_id=org_id, run_id=run_id, student_ref=student.student_id,
                        student_name=student.name, student_email=student.email, reason=reason, level=outcome.level,
                        figures=outcome.figures, account_label=account.label, sender_email=account.sender_email,
                        delivery={}, updated_at=now)
            if skip:
                session.add(AtRiskCase(**base, state="skipped", skip_reason=skip))
                counts["skipped"] += 1
                if skip in {"missing_email", "email_unclear"}:
                    issues.append({"reason": reason, "student_ref": student.student_id, "student_name": student.name,
                                   "issue": skip})
                continue
        values = template_values(student, reason, outcome.level, outcome.figures, config.rules,
                                 config.guidance[reason], account.sender_name)
        draft = drafter.draft(reason, values)  # outside any database transaction
        with write_transaction(engine) as session:
            _fenced(session, owner, job_id)
            case = AtRiskCase(**base, subject=draft["subject"], body=draft["body"], draft_source=draft["source"],
                              state="pending_review" if config.review_required else "sending")
            case.delivery = {"draft_note": draft["note"], "prompt_version": draft["prompt_version"]}
            session.add(case)
            session.flush()
            case_id = case.id
        counts["drafted"] += 1
        if config.review_required:
            counts["awaiting_review"] += 1
            continue
        state = _deliver(engine, mailer, case_id, reason, student.email, draft["subject"], draft["body"])
        counts["sent" if state == "sent" else "failed"] += 1


def _count(counts, state):
    if state == "skipped":
        counts["skipped"] += 1
        return
    counts["drafted"] += 1
    if state == "pending_review":
        counts["awaiting_review"] += 1
    elif state == "sent":
        counts["sent"] += 1
    elif state == "failed":
        counts["failed"] += 1


def _deliver(engine, mailer, case_id, reason, to, subject, body):
    try:
        record, state = mailer.send(reason, to, subject, body, "case-" + case_id), "sent"
    except MailError as failure:
        record, state = {"error": failure.code, "at": time.time()}, "failed"
    with write_transaction(engine) as session:
        case = session.get(AtRiskCase, case_id)
        case.state, case.updated_at = state, time.time()
        case.delivery = {**(case.delivery or {}), **record}
        if state == "sent":
            case.sent_at = record["at"]
    return state


def totals(counts):
    keys = ("found", "drafted", "sent", "skipped", "failed", "awaiting_review")
    return {k: sum(c.get(k, 0) for c in counts.values()) for k in keys}


def build_report(run, org_name, counts, issues, config, distinct_students):
    names = config.rules.level_names if config else {"high": "High", "medium": "Medium", "low": "Low"}
    all_counts = totals(counts) if counts else {}
    lines = [f"At-risk student check for {org_name}", f"Date: {run.run_date} · Trigger: {run.trigger}",
             f"Result: {'COMPLETED' if run.state == 'completed' else 'STOPPED - ' + (run.error or 'error').replace('_', ' ')}", ""]
    if all_counts:
        lines += [f"Students found at risk: {distinct_students}",
                  f"At-risk cases (one per student per reason): {all_counts['found']}",
                  f"Emails drafted: {all_counts['drafted']}",
                  f"Emails sent: {all_counts['sent']}",
                  f"Awaiting your review: {all_counts['awaiting_review']}",
                  f"Skipped: {all_counts['skipped']}",
                  f"Failed: {all_counts['failed']}", "", "By reason:"]
        for reason in REASONS:
            c = counts.get(reason)
            if c:
                lines.append(f"- {reason.upper()}: found {c['found']}, drafted {c['drafted']}, sent {c['sent']}, "
                             f"awaiting review {c['awaiting_review']}, skipped {c['skipped']}, failed {c['failed']}")
    expected = expected_count(run.message)
    if expected is not None:
        lines += ["", f"Today's message said {expected} students; the agent found {distinct_students}."
                  + ("" if expected == distinct_students else " Please check the difference.")]
    if issues:
        lines += ["", "Needs your attention (not emailed):"]
        for item in issues[:200]:
            who = f"{item['student_name']} ({item['student_ref']})" if item.get("student_ref") else "Portal"
            lines.append(f"- {who}: {item['issue'].replace('_', ' ')}" + (f" [{item['reason']}]" if item.get("reason") else ""))
    lines += ["", f"Level names: {names['high']} / {names['medium']} / {names['low']}.",
              "Review drafts in PolicyGuard → At-risk students."]
    return "\n".join(lines)


def _finish(session, job, run, state, error, counts, issues, settings, config, mailer=None, deliver=False):
    run.state, run.error, run.finished_at = state, error, time.time()
    run.counts, run.issues = counts, issues
    distinct = session.scalar(select(func.count(func.distinct(AtRiskCase.student_ref))).where(AtRiskCase.run_id == run.id)) or 0
    org = session.get(Organization, run.organization_id)
    run.report = build_report(run, org.name if org else "", counts, issues, config, distinct)
    run.report_delivery = {"status": "pending" if deliver and config and config.report_recipient else "not_configured"}
    job.state = "completed" if state == "completed" else "failed"
    job.last_error = error
    job.result = {"run_id": run.id, "run_state": state, **(totals(counts) if counts else {})}
    job.lease_owner, job.lease_expires_at = None, None
    queue.emit(session, job, job.state, {"run_id": run.id, "error": error})
    if deliver and config and config.report_recipient and mailer:
        # Return delivery args so the caller sends after the transaction commits.
        subject = f"At-risk check {run.run_date}: {'completed' if state == 'completed' else 'stopped'}"
        return (run.id, config.report_recipient, run.report, config.report_account, subject, mailer)
    return None


def deliver_report(engine, run_id, recipient, report, reason, subject, mailer):
    try:
        record = mailer.send(reason, recipient, subject, report, "report-" + run_id, allow_redirect=False)
        result = {"status": "sent", **record}
    except MailError as failure:
        result = {"status": "failed", "error": failure.code}
    with write_transaction(engine) as session:
        session.get(AtRiskRun, run_id).report_delivery = result
    return result


def send_case(engine, settings, org_id, case_id, user_id):
    """Approve and send one draft. Guarded so double clicks or reruns never send twice."""
    now = time.time()
    with write_transaction(engine) as session:
        case = session.get(AtRiskCase, case_id)
        if not case or case.organization_id != org_id:
            raise queue.QueueError("not_found", 404)
        if case.state not in ("pending_review", "failed"):
            raise queue.QueueError("case_not_sendable", 409)
        config, _ = load_config(session, org_id)
        duplicate = recent_duplicate(session, org_id, case.student_ref, case.reason, config.cooldown_days, now, case.id)
        if duplicate in {"sent_within_cooldown", "already_sending"}:
            case.state, case.skip_reason, case.updated_at = "skipped", duplicate, now
            return case_id, "skipped"
        if not case.student_email:
            raise queue.QueueError("recipient_missing", 409)
        case.state, case.reviewed_by, case.reviewed_at, case.updated_at = "sending", user_id, now, now
        account = config.accounts[case.reason]
        case.account_label, case.sender_email = account.label, account.sender_email
        reason, to, subject, body = case.reason, case.student_email, case.subject, case.body
    state = _deliver(engine, Mailer(settings, config), case_id, reason, to, subject, body)
    return case_id, state


def case_view(case: AtRiskCase, level_names=None):
    names = level_names or {"high": "High", "medium": "Medium", "low": "Low"}
    return {"id": case.id, "run_id": case.run_id, "student_ref": case.student_ref, "student_name": case.student_name,
            "student_email": case.student_email, "reason": case.reason, "level": case.level,
            "level_name": names.get(case.level, case.level), "figures": case.figures, "account_label": case.account_label,
            "sender_email": case.sender_email, "subject": case.subject, "body": case.body,
            "draft_source": case.draft_source, "state": case.state, "skip_reason": case.skip_reason,
            "review_note": case.review_note, "edited": case.edited, "reviewed_by": case.reviewed_by,
            "reviewed_at": case.reviewed_at, "sent_at": case.sent_at, "created_at": case.created_at,
            "delivery": {k: v for k, v in (case.delivery or {}).items() if k != "prompt_version"}}


def live_summary(session, run_id):
    rows = session.execute(select(AtRiskCase.state, func.count()).where(AtRiskCase.run_id == run_id)
                           .group_by(AtRiskCase.state)).all()
    summary = {state: count for state, count in rows}
    summary["students"] = session.scalar(select(func.count(func.distinct(AtRiskCase.student_ref)))
                                         .where(AtRiskCase.run_id == run_id)) or 0
    return summary


def run_view(session, run: AtRiskRun, detail=False):
    requester = session.get(User, run.requested_by)
    view = {"id": run.id, "job_id": run.job_id, "trigger": run.trigger, "run_date": run.run_date, "state": run.state,
            "error": run.error, "counts": run.counts, "totals": totals(run.counts) if run.counts else {},
            "issue_count": len(run.issues or []), "created_at": run.created_at, "started_at": run.started_at,
            "finished_at": run.finished_at, "requested_by": requester.display_name if requester else "",
            "live": live_summary(session, run.id), "report_delivery": run.report_delivery,
            "expected_from_message": expected_count(run.message)}
    if detail:
        view.update(report=run.report, issues=run.issues, message=run.message)
    return view


def latest_run_id(session: Session, org_id):
    return session.scalar(select(AtRiskRun.id).where(AtRiskRun.organization_id == org_id,
        AtRiskRun.state.in_(("completed", "failed"))).order_by(AtRiskRun.created_at.desc()).limit(1))
