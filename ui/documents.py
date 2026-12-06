"""Phase 1 document/evidence workspace; no new audit or repair agents."""
import streamlit as st
from config import MAX_UPLOAD_BYTES
from domain.evidence import Citation
from rag.document_ingestor import get_ingestor
from rag.evidence_service import search_evidence, validate_citation
from rag.reference_catalog import load_catalog


def render_documents():
    st.subheader("Documents, versions and evidence")
    st.caption("Originals are preserved. Retrieval checks source text; it does not certify compliance.")
    try:
        ingestor = get_ingestor()
        documents = ingestor.list_ingested_documents()
        catalog = load_catalog()
    except Exception as exc:
        st.error(f"Evidence workspace unavailable: {exc}")
        return
    choices = {d["document_id"]: d for d in documents}
    upload_target = st.selectbox("Upload as", [None, *choices], key="pg_upload_target",
        format_func=lambda key: "New document" if key is None else
        f"New version of {choices[key]['source_file']} ({key[4:12]})")
    uploaded = st.file_uploader("PDF, DOCX or UTF-8 TXT (10 MB maximum)", type=["pdf", "docx", "txt"], key="pg_upload")
    if st.button("Preserve and index document", key="pg_ingest", disabled=uploaded is None):
        try:
            if uploaded.size > MAX_UPLOAD_BYTES:
                st.error("File exceeds the 10 MB limit.")
            else:
                with st.spinner("Preserving original and indexing evidence…"):
                    result = ingestor.ingest_document(uploaded.getvalue(), uploaded.name,
                        ingestor._detect_doc_type(uploaded.name), upload_target,
                        choices[upload_target]["version_id"] if upload_target else None)
                st.session_state.pg_upload_notice = ("Existing version reused" if result.duplicate else "Original preserved and version indexed") + f": {result.version_id[4:16]}"
                st.rerun()
        except Exception as exc:
            st.error(f"Upload did not complete: {exc}. If the source was preserved, retry to finish indexing.")
    if st.session_state.get("pg_upload_notice"):
        st.success(st.session_state.pg_upload_notice)

    st.markdown("#### Reference framework")
    st.selectbox("Framework", [catalog.title], key="pg_framework")
    st.caption("12 source-matched official excerpts; independent human/legal review pending. Historical as-adopted text.")
    with st.expander("Scope, official passages and simplified explanations"):
        for limitation in catalog.limitations:
            st.write(limitation)
        st.markdown(f"[Official XML source]({catalog.source_url})")
        st.code(catalog.version_id)
        for requirement in catalog.requirements:
            st.markdown(f"**{requirement.location.section} — {requirement.title}**")
            st.text(requirement.text)
            st.caption("Official applicability context: " + requirement.heading_context + " " + requirement.applicability_context)
            st.caption("Simplified explanation (not official text): " + requirement.explanation)

    if documents:
        document_id = st.selectbox("Document", list(choices), key="pg_document",
            format_func=lambda key: f"{choices[key]['source_file']} ({key[4:12]})")
        versions = ingestor.repository.versions(document_id)
        by_version = {v.version_id: v for v in reversed(versions)}
        version_id = st.selectbox("Version", list(by_version), key="pg_version",
            format_func=lambda key: f"{by_version[key].created_at} — {key[4:16]}")
        record = by_version[version_id]
        if ingestor.index.status(record.spans) != "INDEXED":
            st.warning("Original preserved, indexing incomplete. Retry upload or evidence retrieval to finish indexing.")
        for warning in record.warnings:
            st.warning(warning)
        st.caption(f"{len(record.spans)} chunks • Original SHA-256: {record.content_sha256}")
        try:
            st.download_button("Download preserved original", ingestor.repository.original(version_id),
                               file_name=record.filename, key="pg_original")
        except Exception as exc:
            st.error(f"Original integrity check failed: {exc}")
        with st.expander("Version metadata and normalized source text"):
            st.json(record.model_dump(exclude={"normalized_text", "spans"}))
            st.text(record.normalized_text)
        query = st.text_input("Find policy and reference evidence", key="pg_query",
                              placeholder="e.g. retention period or contact details")
        if st.button("Retrieve exact evidence", key="pg_search", disabled=not query.strip()):
            try:
                with st.spinner("Retrieving within the selected versions…"):
                    result = search_evidence(query, version_id, catalog.version_id)
                st.session_state.pg_evidence = (query, result)
            except Exception as exc:
                st.error(f"Retrieval failed: {exc}")
                st.session_state.pop("pg_evidence", None)
        saved = st.session_state.get("pg_evidence")
        if saved and saved[0] == query and saved[1]["scope"] == {
            "document_version_id": version_id, "framework_version_id": catalog.version_id}:
            result = saved[1]
            st.info(result["notice"])
            for label, rows in [("Policy evidence", result["policy_evidence"]), ("Official reference evidence", result["reference_evidence"])]:
                st.markdown(f"#### {label}")
                if not rows:
                    st.warning("No evidence found. Absence of a retrieval hit is not a finding of noncompliance.")
                for row in rows:
                    st.text(row["text"])
                    citation = Citation(**{k: row[k] for k in ("source_id", "chunk_id", "version_id", "start", "end")}, quote=row["text"])
                    try:
                        validate_citation(citation)
                        st.caption("Exact source quotation validated — substantive support has not been judged.")
                    except Exception as exc:
                        st.error(f"Invalid evidence: {exc}")
                    st.json(citation.model_dump() | {"location": row["location"]}, expanded=False)
                    if "heading_context" in row:
                        st.caption(row["heading_context"] + " " + row["applicability_context"])
            with st.expander("Measured cache counters"):
                st.caption("Document retrieval counters are cumulative for this ingestor. Reference retrieval counters cover this request. Embedding counters are shared by both indexes for this process; do not add them together.")
                st.json(result["metrics"])
        from ui.audits import render_audits
        render_audits(version_id, catalog)
    else:
        st.info("Upload a document to inspect versions and retrieve source-grounded evidence.")

    with st.expander("Legacy uploads (before document versioning)"):
        st.caption("Legacy chunks remain separate. Re-upload original files to create traceable versions; no original bytes can be reconstructed from old chunks.")
        try:
            from rag.legacy_documents import list_legacy_documents, search_legacy_documents
            old = list_legacy_documents()
            if old:
                st.json(old)
                legacy_query = st.text_input("Search legacy chunks", key="pg_legacy_query")
                if st.button("Search unversioned uploads", disabled=not legacy_query.strip()):
                    for match in search_legacy_documents(legacy_query):
                        st.text(match["text"])
                        st.caption(match["source_file"] + " — " + match["notice"])
            else:
                st.caption("No legacy uploads found.")
        except Exception as exc:
            st.warning(f"Legacy storage could not be read: {exc}")
