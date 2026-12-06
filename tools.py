"""
Custom tools for the Autonomous Compliance & Audit Agent.

Each tool is a LangChain @tool that the LangGraph agent can invoke.
Tools provide: web search, regulation lookup, compliance checking,
and audit report generation.
"""

import logging
from datetime import datetime, timezone

from langchain_core.tools import tool
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential_jitter,
    retry_if_exception_type,
    before_sleep_log,
)

from config import (
    SEARCH_MAX_RESULTS,
    SUPPORTED_FRAMEWORKS,
    SEARCH_RETRY_ATTEMPTS,
    SEARCH_RETRY_INITIAL_WAIT,
    SEARCH_RETRY_MAX_WAIT,
    SEARCH_RETRY_JITTER,
    SEARCH_TIMEOUT,
)
from regulations import lookup, search_knowledge_base, get_frameworks, get_sections

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Tool 1 — Web Search for Regulations (with Tenacity Resilience)
# ──────────────────────────────────────────────
def _build_search_with_retry():
    """Build a retry-wrapped DuckDuckGo search function.

    Uses tenacity for production-grade fault tolerance:
    - Exponential backoff with jitter to avoid thundering herd
    - Configurable retry attempts, wait bounds, and timeout
    - Logs retry attempts for observability
    """

    @retry(
        stop=stop_after_attempt(SEARCH_RETRY_ATTEMPTS),
        wait=wait_exponential_jitter(
            initial=SEARCH_RETRY_INITIAL_WAIT,
            max=SEARCH_RETRY_MAX_WAIT,
            jitter=SEARCH_RETRY_JITTER,
        ),
        retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError, Exception)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _search_ddg(query: str, max_results: int) -> list[dict]:
        """Execute DuckDuckGo search with timeout and retry protection."""
        from ddgs import DDGS

        with DDGS(timeout=SEARCH_TIMEOUT) as ddgs:
            return list(ddgs.text(query, max_results=max_results))

    return _search_ddg


_search_with_retry = _build_search_with_retry()


@tool
def search_regulations(query: str) -> str:
    """Search the web for the latest regulatory updates, compliance news,
    enforcement actions, and guidelines using DuckDuckGo.

    Uses exponential backoff with jitter for resilient retries on
    network failures and timeouts.

    Use this tool when you need current/recent information about regulations,
    enforcement actions, compliance trends, or when the built-in knowledge
    base may not have the latest updates.

    Args:
        query: The search query about regulations or compliance topics.
               Be specific for better results.
               Example: "GDPR enforcement actions 2025" or "SOC 2 Type II audit requirements"
    """
    try:
        raw_results = _search_with_retry(query, SEARCH_MAX_RESULTS)

        if not raw_results:
            return "No search results found. Try refining your query."

        # Format results for the LLM
        formatted = []
        for i, result in enumerate(raw_results, 1):
            title = result.get("title", "No title")
            snippet = result.get("body", "No snippet")
            link = result.get("href", "No link")
            formatted.append(f"[{i}] **{title}**\n    {snippet}\n    Source: {link}")

        return "\n\n".join(formatted)

    except Exception as e:
        return (
            f"Search failed after {SEARCH_RETRY_ATTEMPTS} attempts: {str(e)}. "
            f"Try a different query or check network connectivity."
        )


# ──────────────────────────────────────────────
#  Tool 2 — Regulation Lookup
# ──────────────────────────────────────────────
@tool
def lookup_regulation(framework: str, section: str = "") -> str:
    """Look up specific articles, sections, or controls from the built-in
    regulatory knowledge base.

    These are legacy explanatory summaries, not source-verified legal text.
    Available frameworks: GDPR, SOC 2, HIPAA, PCI-DSS, ISO 27001.

    Args:
        framework: The compliance framework to look up.
                   Must be one of: GDPR, SOC 2, HIPAA, PCI-DSS, ISO 27001
        section: Optional. The specific article or section to look up.
                 Example: "Article 17" for GDPR, "CC6" for SOC 2,
                 "Requirement 8" for PCI-DSS.
                 If empty, returns all available sections for the framework.
    """
    # Validate framework
    framework_match = None
    for fw in get_frameworks():
        if fw.lower() == framework.lower() or framework.lower() in fw.lower():
            framework_match = fw
            break

    if not framework_match:
        return (
            f"Framework '{framework}' not found. "
            f"Available frameworks: {', '.join(SUPPORTED_FRAMEWORKS)}"
        )

    # If no section specified, list all sections
    if not section:
        sections = get_sections(framework_match)
        section_list = "\n".join(f"  • {s}" for s in sections)
        return (
            f"📋 **{framework_match}** — Available sections:\n{section_list}\n\n"
            f"Specify a section for detailed information."
        )

    # Look up specific section
    result = lookup(framework_match, section)
    if result:
        return (
            f"📋 **{framework_match} — {section}**\n"
            "Legacy explanatory summary; not source-verified legal text.\n"
            f"**Title:** {result['title']}\n\n"
            f"**Summary:**\n{result['summary']}"
        )

    # Try searching the knowledge base
    search_results = search_knowledge_base(f"{framework_match} {section}")
    if search_results:
        matches = []
        for r in search_results[:3]:
            matches.append(
                f"• **{r['framework']} — {r['section']}**: {r['title']}\n"
                f"  {r['summary'][:200]}..."
            )
        return (
            f"Section '{section}' not found exactly in {framework_match}. "
            "These related matches are legacy explanatory summaries, not source-verified legal text.\n"
            f"Related matches:\n\n" + "\n\n".join(matches)
        )

    return f"Section '{section}' not found in {framework_match}. Use lookup_regulation with just the framework name to see available sections."


# ──────────────────────────────────────────────
#  Tool 3 — Compliance Checker
# ──────────────────────────────────────────────
@tool
def check_compliance(
    policy_description: str,
    framework: str,
) -> str:
    """Evaluate a described policy or practice against a specific compliance
    framework's requirements and return a structured assessment.

    Use this tool when the user describes a policy, practice, or system
    configuration and wants to know if it meets compliance requirements.

    Args:
        policy_description: A detailed description of the policy, practice,
                            or system configuration to evaluate.
                            Example: "We store passwords using MD5 hashing
                            with no salt"
        framework: The compliance framework to check against.
                   Must be one of: GDPR, SOC 2, HIPAA, PCI-DSS, ISO 27001
    """
    # Find framework
    framework_match = None
    for fw in get_frameworks():
        if fw.lower() == framework.lower() or framework.lower() in fw.lower():
            framework_match = fw
            break

    if not framework_match:
        return (
            f"Framework '{framework}' not recognized. "
            f"Available: {', '.join(SUPPORTED_FRAMEWORKS)}"
        )

    # Get all sections for context
    all_sections = get_sections(framework_match)

    # Search knowledge base for relevant sections
    relevant = search_knowledge_base(policy_description)
    framework_relevant = [r for r in relevant if r["framework"] == framework_match]

    # Build assessment context
    relevant_sections_text = ""
    if framework_relevant:
        for r in framework_relevant[:5]:
            relevant_sections_text += (
                f"\n• **{r['section']}** — {r['title']}: {r['summary']}"
            )
    else:
        relevant_sections_text = "\n• No directly matching sections found in knowledge base."

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return (
        f"╔══════════════════════════════════════════════╗\n"
        f"║        COMPLIANCE CHECK ASSESSMENT          ║\n"
        f"╚══════════════════════════════════════════════╝\n\n"
        f"📅 **Date:** {timestamp}\n"
        f"📋 **Framework:** {framework_match}\n"
        f"📝 **Policy Under Review:**\n{policy_description}\n\n"
        f"━━━ Relevant Regulatory Requirements ━━━\n"
        "Legacy explanatory summaries; not source-verified legal text.\n"
        f"{relevant_sections_text}\n\n"
        f"━━━ Available Framework Sections ━━━\n"
        f"{', '.join(all_sections)}\n\n"
        f"⚠️  Based on the relevant requirements above, analyze whether the "
        f"described policy meets {framework_match} compliance standards. "
        f"Identify specific gaps, assign risk severity levels "
        f"(🔴 Critical / 🟠 High / 🟡 Medium / 🟢 Low), and provide "
        f"actionable remediation recommendations."
    )


# ──────────────────────────────────────────────
#  Tool 4 — Audit Report Generator
# ──────────────────────────────────────────────
@tool
def generate_audit_report(
    title: str = "",
    scope: str = "",
    findings: str = "",
    framework: str = "General",
    policy_description: str = "",
    compliance_status: str = "",
    risk_severity: str = "",
    remediation_steps: str = "",
) -> str:
    """Generate a comprehensive, structured compliance audit report in Markdown format.

    Use this tool to produce a formal audit report after completing a compliance
    review or assessment. The report includes standardized sections for
    executive summary, findings, risk assessment, and recommendations.

    Args:
        title: Title of the audit report.
               Example: "Q1 2025 GDPR Compliance Audit Report"
        scope: Scope of the audit — what was reviewed.
               Example: "Customer data processing pipeline and consent management system"
        findings: Summary of key findings from the audit.
                  Example: "1. Consent records missing timestamps. 2. No DPIA conducted for new AI feature."
        framework: The primary compliance framework for this audit.
                   Example: "GDPR"
        policy_description: Alias for scope — the policy or practice reviewed.
        compliance_status: Optional overall status, e.g. "Non-Compliant".
        risk_severity: Optional overall severity, e.g. "Critical".
        remediation_steps: Optional remediation actions to append to the findings.
    """
    # Small local models routinely call this with check_compliance's argument
    # names and omit title/scope/findings. Those used to be required, so the
    # call raised a validation error and the error text surfaced as the
    # "report". Accept the aliases the models actually emit and build the
    # report from whatever the model did supply — never invent content.
    scope = (scope or policy_description).strip()
    title = (title or (f"{framework} Compliance Audit Report" if framework else "Compliance Audit Report")).strip()

    findings = (findings or "").strip()
    if not findings:
        parts = []
        if compliance_status:
            parts.append(f"- **Compliance status:** {compliance_status}")
        if risk_severity:
            parts.append(f"- **Risk severity:** {risk_severity}")
        if scope:
            parts.append(f"- **Reviewed:** {scope}")
        findings = "\n".join(parts) if parts else "_No findings were supplied by the auditor agent._"
    if remediation_steps:
        findings = f"{findings}\n\n**Remediation steps:**\n{remediation_steps}"

    if not scope:
        scope = "_Scope not specified by the auditor agent._"

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    report = f"""
╔══════════════════════════════════════════════════════════════╗
║                   COMPLIANCE AUDIT REPORT                    ║
╚══════════════════════════════════════════════════════════════╝

# {title}

| Field             | Detail                                    |
|-------------------|-------------------------------------------|
| **Date**          | {timestamp}                               |
| **Framework**     | {framework}                               |
| **Scope**         | {scope}                                   |
| **Auditor**       | Autonomous Compliance & Audit Agent       |
| **Status**        | Completed                                 |

---

## 1. Executive Summary

This audit report covers the compliance assessment of the following scope:

> {scope}

The assessment was conducted against the **{framework}** compliance framework.

---

## 2. Audit Scope & Methodology

**Scope:** {scope}

**Methodology:**
- Automated regulatory knowledge base lookup
- Real-time web search for latest regulatory guidance
- Framework-specific compliance gap analysis
- Risk-based severity classification

---

## 3. Findings

{findings}

---

## 4. Risk Assessment Matrix

| Severity | Icon | Description                                        |
|----------|------|----------------------------------------------------|
| Critical | 🔴   | Immediate action required — regulatory violation    |
| High     | 🟠   | Significant gap — must be addressed within 30 days  |
| Medium   | 🟡   | Notable gap — should be addressed within 90 days    |
| Low      | 🟢   | Minor improvement opportunity                       |

---

## 5. Recommendations

_Based on the findings above, provide specific, actionable recommendations 
with assigned owners, deadlines, and priority levels._

---

## 6. Action Items

| # | Action Item | Priority | Owner | Deadline | Status    |
|---|-------------|----------|-------|----------|-----------|
| 1 | TBD         | TBD      | TBD   | TBD      | ⏳ Open   |

---

## 7. Appendix

- **Regulatory References:** {framework} official documentation
- **Agent Version:** Autonomous Compliance & Audit Agent v1.0
- **Report Generated:** {timestamp}

---
_This report was generated by the Autonomous Compliance & Audit Agent.
All findings should be reviewed by qualified compliance professionals._
"""
    return report.strip()


# ──────────────────────────────────────────────
#  Knowledge Graph Instance & Tools
# ──────────────────────────────────────────────
from config import KG_FILE_PATH, KG_EXTRACTION_PROMPT
from kg_store import KnowledgeGraphStore
import json

_kg_store = KnowledgeGraphStore(KG_FILE_PATH)


@tool
def add_to_knowledge_graph(text: str, source_name: str = "User Document") -> str:
    """Extract entities and relations from unstructured text and map them to the Knowledge Graph.
    
    Use this tool to parse policies, requirements, and regulations into structured nodes and edges.
    
    Args:
        text: The unstructured compliance text to extract triplets from.
        source_name: Optional identifier for the source (e.g. "GDPR Article 33", "Company Password Policy").
    """
    try:
        from langchain_core.messages import HumanMessage
        from llm_factory import get_chat_model, message_text
        import re

        llm = get_chat_model(
            temperature=0.0,  # Zero temp for structured JSON extraction
        )

        prompt = KG_EXTRACTION_PROMPT.format(text=text)
        response = llm.invoke([HumanMessage(content=prompt)])
        # Normalise: Gemini returns content as a list of blocks, not a str, so
        # calling .strip() on it directly raised "'list' object has no
        # attribute 'strip'" and the extraction silently produced nothing.
        content = message_text(response).strip()

        # Find JSON array using regex
        json_match = re.search(r"\[\s*\{.*\}\s*\]", content, re.DOTALL)
        if json_match:
            json_str = json_match.group(0)
        else:
            json_str = content
            
        triplets = json.loads(json_str)
        if not isinstance(triplets, list):
            return "Failed to parse triplet list from LLM response. Response: " + content

        added_count = 0
        for item in triplets:
            src = item.get("source")
            rel = item.get("relation")
            tgt = item.get("target")
            reason = item.get("reason", "")
            
            if src and rel and tgt:
                _kg_store.add_triplet(
                    source=src,
                    relation=rel,
                    target=tgt,
                    metadata={"source_name": source_name, "reason": reason, "timestamp": datetime.now(timezone.utc).isoformat()}
                )
                added_count += 1
                
        return f"Successfully processed text and mapped {added_count} relationship(s) to the local Knowledge Graph."

    except Exception as e:
        return f"Error extracting and mapping to Knowledge Graph: {str(e)}"


@tool
def query_knowledge_graph(entity: str, depth: int = 1) -> str:
    """Query the local knowledge graph for relations and paths connected to a specific entity.
    
    Use this tool to discover constraints, policies, or rules connected to a concept (e.g., "MFA", "Audit Log").
    
    Args:
        entity: The entity concept to search for.
        depth: The neighborhood depth traversal (default is 1).
    """
    try:
        neighborhood = _kg_store.query_neighborhood(entity, depth=depth)
        if not neighborhood:
            # Search by substring
            all_triplets = _kg_store.get_all_triplets()
            matches = []
            entity_lower = entity.lower()
            for u, rel, v, data in all_triplets:
                if entity_lower in u.lower() or entity_lower in v.lower():
                    matches.append((u, rel, v))
            
            if not matches:
                return f"Entity '{entity}' not found in the Knowledge Graph."
            neighborhood = matches

        lines = [f"Neighborhood context for entity '{entity}':"]
        for u, rel, v in neighborhood:
            lines.append(f"  • ({u}) --[{rel}]--> ({v})")
        return "\n".join(lines)
    except Exception as e:
        return f"Error querying Knowledge Graph: {str(e)}"


@tool
def detect_kg_violations() -> str:
    """Scan the local knowledge graph network to find overlapping constraints and compliance violations.
    
    Examines all relations and paths in the NetworkX graph to detect direct or indirect contradictions.
    """
    try:
        violations = _kg_store.find_violations()
        if not violations:
            stats = _kg_store.get_stats()
            return f"No compliance violations detected in the graph network ({stats['num_nodes']} nodes, {stats['num_edges']} edges)."

        lines = [f"⚠️ Detected {len(violations)} compliance violation(s) / constraint conflict(s) in the graph network:"]
        for idx, v in enumerate(violations, 1):
            lines.append(f"\n[{idx}] {v['type']}:")
            lines.append(f"    Description: {v['description']}")
            if v["type"] == "Indirect Conflict":
                lines.append(f"    Path: {' -> '.join(v['path'])}")
                lines.append(f"    Direct relation: {v['direct_relation']}")
        return "\n".join(lines)
    except Exception as e:
        return f"Error detecting graph violations: {str(e)}"


@tool
def search_uploaded_documents(query: str) -> str:
    """Search user-uploaded documents (e.g. organizational policies, architecture diagrams,
    previous audit results) for semantic matches.
    
    Use this tool to verify if the organization's own documents or described policies
    have specific requirements, processes, or configurations defined.
    
    Args:
        query: The search query to match against uploaded documents.
    """
    try:
        from rag.document_ingestor import get_ingestor
        ingestor = get_ingestor()
        results = ingestor.search(query, n_results=5)
        from rag.legacy_documents import search_legacy_documents
        results += search_legacy_documents(query, n_results=5)
        if not results:
            return "No matching information found in user-uploaded documents."
            
        formatted = []
        for i, res in enumerate(results, 1):
            source = res["source_file"]
            page = res["page_number"]
            text = res["text"]
            score = res["similarity_score"]
            location = res.get("location") or {"page": page}
            provenance = res.get("provenance", res.get("scope", "uploaded_policy"))
            citation = res.get("chunk_id", "legacy-unversioned: citation validation unavailable")
            formatted.append(f"[{i}] File: {source} (Location: {location}, Similarity: {score:.2f})\n"
                             f"    Scope: {provenance}; Source: {citation}\n    {text}")
            
        return "\n\n".join(formatted)
    except Exception as e:
        return f"Error searching uploaded documents: {str(e)}"


# ──────────────────────────────────────────────
#  Export all tools
# ──────────────────────────────────────────────
ALL_TOOLS = [
    search_regulations,
    lookup_regulation,
    check_compliance,
    generate_audit_report,
    add_to_knowledge_graph,
    query_knowledge_graph,
    detect_kg_violations,
    search_uploaded_documents,
]
