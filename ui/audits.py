"""Focused Phase 2 controls; full workspace and clause repairs remain later phases."""
import streamlit as st
from domain.audit import AuditInput, AuditReview
from auditing import service


def render_audits(version_id, catalog):
    st.markdown("#### Evidence-grounded document audit")
    if st.session_state.get("pg_audit_review_notice"):
        message, failed = st.session_state.pop("pg_audit_review_notice")
        (st.error if failed else st.success)(message)
    st.caption("Audits use the complete extracted document (up to 2,400 characters) and 1–3 selected requirements. Maximum five sequential LLM calls, one critic revision. The historical reference catalog still requires human review.")
    options = {r.requirement_id: r.title for r in catalog.requirements}
    selected = st.multiselect("Requirements to audit", list(options), default=["GDPR-13-2-a"],
        format_func=lambda key: f"{key} — {options[key]}", max_selections=3, key="pg_audit_requirements")
    if st.button("Run document audit", key="pg_run_audit", disabled=not selected):
        try:
            with st.spinner("Extracting statements, auditing evidence and checking findings…"):
                record = service.run_audit(AuditInput(document_version_id=version_id,
                    framework_version_id=catalog.version_id, requirement_ids=selected))
            st.session_state.pg_selected_audit = record["audit_id"]
        except Exception as exc:
            st.error(f"Audit could not start: {exc}")
    records = service.repository().list(version_id)
    by_id = {r["audit_id"]: r for r in records if r["scope"]["framework_version_id"] == catalog.version_id}
    if not by_id:
        st.caption("No saved document audits for this version.")
        return
    if st.session_state.get("pg_selected_audit") not in by_id:
        st.session_state.pg_selected_audit = next(iter(by_id))
    audit_id = st.selectbox("Saved audit", list(by_id), key="pg_selected_audit",
        format_func=lambda key: f"{by_id[key]['created_at']} — {key[-8:]} — {by_id[key]['status']}")
    record = by_id[audit_id]
    st.write(f"Status: **{record['status']}** · Machine verification: **{record['verification_state']}**")
    if record["status"] == "RUNNING":
        st.warning("This saved run is still running or was interrupted. It has no completed verification. Start a new audit to retry.")
    for error in record["errors"]:
        st.error(f"{error['code']}: {error['detail']}")
    for finding in record["findings"]:
        st.write(f"**{finding['requirement_id']} — {finding['category']}** ({finding['verification_state']})")
        st.text(finding["reasoning"])
        if finding["uncertainty"]:
            st.warning(finding["uncertainty"])
        for label, field in (("Policy quote", "policy_citations"), ("Official quote", "reference_citations")):
            for citation in finding.get(field, []):
                st.caption(label)
                st.text(citation["quote"])
                st.json(citation, expanded=False)
    with st.expander("Audit scope, extracted statements and measured model calls"):
        st.json({k: record.get(k) for k in ("audit_id", "scope", "statements", "critic_revisions", "llm_calls", "latency_ms", "calls", "critic")})
    if record["status"] == "NEEDS_REVIEW":
        st.info(record["review_reason"])
        choice = st.selectbox("Review decision", ["acknowledge", "reject"], key="pg_review_choice")
        rationale = st.text_area("Review rationale", key=f"pg_review_rationale_{audit_id}")
        st.caption("Acknowledgment records your review only. It does not upgrade machine validation, change the document or certify compliance.")
        def save_review():
            try:
                service.repository().review(audit_id, AuditReview(expected_revision=record["revision"],
                    document_version_id=version_id, framework_version_id=catalog.version_id,
                    decision=st.session_state.pg_review_choice,
                    rationale=st.session_state[f"pg_review_rationale_{audit_id}"]))
                st.session_state.pg_audit_review_notice = ("Review saved for this audit.", False)
            except Exception as exc:
                st.session_state.pg_audit_review_notice = (f"Review could not be saved: {exc}", True)
        st.button("Save this audit review", key="pg_review_save", disabled=not rationale.strip(), on_click=save_review)
    elif record["review"]:
        st.json(record["review"])
