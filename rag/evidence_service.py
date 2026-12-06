"""Selected-version policy/reference retrieval shared by UI and REST API."""
from domain.evidence import Citation, EvidenceError
from rag.document_ingestor import get_ingestor
from rag.reference_catalog import load_catalog
from rag.evidence_index import EvidenceIndex


def search_evidence(query: str, document_version_id: str, framework_version_id: str, n_results: int = 5):
    if not query.strip() or len(query) > 10000 or not 1 <= n_results <= 20:
        raise EvidenceError("Invalid query or result count")
    catalog = load_catalog()
    if framework_version_id != catalog.version_id:
        raise EvidenceError("Unknown framework version; refresh the framework catalog")
    ingestor = get_ingestor()
    document = ingestor.repository.get(document_version_id)
    scope = {"document_version_id": document.version_id, "framework_version_id": catalog.version_id}
    policy_spans = [{**s.model_dump(), "document_id": document.document_id,
                     "source_file": document.filename, "provenance": "uploaded_policy"} for s in document.spans]
    policy = ingestor.index.search(query, policy_spans, scope, n_results)
    reference_index = EvidenceIndex(ingestor.repository, "references", "article13-v1", ingestor.index.embedder)
    references = reference_index.search(query, [r.model_dump() for r in catalog.requirements], scope, n_results)
    return {"scope": scope, "policy_evidence": policy, "reference_evidence": references,
            "document_warnings": document.warnings, "framework_limitations": catalog.limitations,
            "metrics": {"documents": ingestor.index.metrics(), "references": reference_index.metrics()},
            "notice": "Retrieval results are evidence candidates, not compliance findings or verification of organizational controls."}


def validate_citation(citation: Citation):
    if citation.version_id.startswith("fwv_"):
        return load_catalog().validate_citation(citation)
    return get_ingestor().repository.validate_citation(citation)
