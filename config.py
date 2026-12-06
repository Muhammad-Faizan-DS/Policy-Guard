"""
Configuration for the Autonomous Compliance & Audit Agent.
All settings are centralized here for easy customization.
"""

import os
from pathlib import Path

# Load THIS project's .env if python-dotenv is installed. Nothing in this
# project read environment variables before the pluggable-LLM work, so
# .env.example was documentation only — this is what makes a real .env take
# effect. Never commit .env: it holds GOOGLE_API_KEY. It is gitignored.
#
# The path is pinned deliberately. Bare load_dotenv() searches parent
# directories, and on this machine that resolves to an unrelated .env two
# levels up (…/antigravity/.env) — which would silently pull another project's
# settings into this one, and in fact raised OSError on read.
_DOTENV_PATH = Path(__file__).resolve().parent / ".env"
try:
    from dotenv import load_dotenv

    if _DOTENV_PATH.is_file():
        load_dotenv(dotenv_path=_DOTENV_PATH)
except ImportError:  # dotenv is optional — real env vars still work without it
    pass


def _env_str(name: str, default: str) -> str:
    """Read a string env var, falling back to the default when unset/blank."""
    return (os.getenv(name) or "").strip() or default


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env_str(name, str(default)))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env_str(name, str(default)))
    except ValueError:
        return default


# ──────────────────────────────────────────────
#  LLM Provider Selection
# ──────────────────────────────────────────────
# Which backend the agent talks to. Everything else (graph, tools, RAG,
# critic loop, HITL) is identical across providers — only the chat model
# object changes. See llm_factory.get_chat_model().
SUPPORTED_LLM_PROVIDERS = ("ollama", "gemini")

LLM_PROVIDER = _env_str("LLM_PROVIDER", "ollama").lower()
if LLM_PROVIDER not in SUPPORTED_LLM_PROVIDERS:
    raise ValueError(
        f"LLM_PROVIDER must be one of {SUPPORTED_LLM_PROVIDERS}, got {LLM_PROVIDER!r}. "
        "Check your .env file."
    )

# ──────────────────────────────────────────────
#  Ollama  (Local LLM)
# ──────────────────────────────────────────────
OLLAMA_MODEL = _env_str("OLLAMA_MODEL", "llama3.2:3b")   # Must support tool-calling
OLLAMA_BASE_URL = _env_str("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_TEMPERATURE = _env_float("OLLAMA_TEMPERATURE", 0.1)  # Low temp → deterministic audits
OLLAMA_NUM_CTX = _env_int("OLLAMA_NUM_CTX", 8192)           # Context window size

# ──────────────────────────────────────────────
#  Gemini  (Hosted LLM)
# ──────────────────────────────────────────────
GEMINI_MODEL = _env_str("GEMINI_MODEL", "gemini-2.0-flash")
# Secret — environment only. Never hardcode this or commit it to a tracked file.
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

# ──────────────────────────────────────────────
#  Agent Settings
# ──────────────────────────────────────────────
MAX_ITERATIONS = 15                    # Max ReAct loop iterations
RECURSION_LIMIT = 30                   # LangGraph recursion guard
AUDIT_MAX_CALLS = 5                    # extractor, auditor, critic, one revision + critic
AUDIT_TIMEOUT_SECONDS = 120
AUDIT_CONTEXT_WINDOW = 8192
AUDIT_MAX_OUTPUT_TOKENS = 1400
AUDIT_MAX_INPUT_BYTES = 6000           # conservative upper bound, including schema/instructions
AUDIT_MAX_DOCUMENT_CHARS = 2400        # full normalized text required for absence assessment
AUDIT_MAX_REQUIREMENTS = 3

# ──────────────────────────────────────────────
#  Supported Compliance Frameworks
# ──────────────────────────────────────────────
SUPPORTED_FRAMEWORKS = [
    "GDPR",
    "SOC 2",
    "HIPAA",
    "PCI-DSS",
    "ISO 27001",
]

# ──────────────────────────────────────────────
#  DuckDuckGo Search
# ──────────────────────────────────────────────
SEARCH_MAX_RESULTS = 5                 # Number of search results per query

# ──────────────────────────────────────────────
#  Human-in-the-Loop (HITL)
# ──────────────────────────────────────────────
HITL_FLAG = "[HITL_FLAG]"              # Marker the LLM inserts when uncertain
HITL_DISPLAY_MSG = "⚠️ Please verify this clause manually."

# Phrases in the LLM response that also indicate uncertainty
HITL_UNCERTAINTY_PHRASES = [
    "[HITL_FLAG]",
    "please verify this clause manually",
    "manual verification required",
    "human review recommended",
    "requires manual review",
    "uncertain about this clause",
    "consult a compliance professional",
    "this interpretation may vary",
    "ambiguous requirement",
    "not entirely clear",
    "subject to interpretation",
]

# ──────────────────────────────────────────────
#  Vector Store / RAG  (Persistent ChromaDB)
# ──────────────────────────────────────────────
# Runtime-writable paths. On Hugging Face Spaces only /tmp is writable, so the
# Dockerfile points these env vars at /tmp; locally the defaults are unchanged.
CHROMA_PERSIST_DIR = _env_str("CHROMA_DIR", "./chroma_db")   # On-disk storage directory
EMBEDDING_MODEL = "all-MiniLM-L6-v2"               # SentenceTransformer model (explicit, reproducible)
CHROMA_COLLECTION_NAME = "compliance_regulations"   # ChromaDB collection name

# ──────────────────────────────────────────────
#  Resilience / Retry  (Tenacity)
# ──────────────────────────────────────────────
SEARCH_RETRY_ATTEMPTS = 3          # Max retry attempts for web search
SEARCH_RETRY_INITIAL_WAIT = 1      # Initial backoff wait (seconds)
SEARCH_RETRY_MAX_WAIT = 10         # Max backoff wait (seconds)
SEARCH_RETRY_JITTER = 2            # Random jitter (seconds)
SEARCH_TIMEOUT = 15                # Per-request timeout (seconds)

# ──────────────────────────────────────────────
#  Checkpointer Persistence  (SqliteSaver)
# ──────────────────────────────────────────────
CHECKPOINT_DB_PATH = _env_str("CHECKPOINT_DB", "./checkpoints.db")   # SQLite file for LangGraph state

# ──────────────────────────────────────────────
#  Knowledge Graph Config
# ──────────────────────────────────────────────
KG_FILE_PATH = _env_str("KG_FILE", "knowledge_graph.json")   # KG store writes here at runtime

# ──────────────────────────────────────────────
#  Cross-Encoder Reranking
# ──────────────────────────────────────────────
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"   # Cross-encoder model for reranking
RERANKER_TOP_K = 5                                          # Number of results after reranking
RERANKER_INITIAL_CANDIDATES = 20                            # Bi-encoder retrieves this many before reranking

# Minimum reranker relevance score a retrieved regulation chunk must reach for
# the audit to rest on solid ground. The ms-marco cross-encoder emits unbounded
# logits (roughly -11..+11); a score at/above 0.0 indicates the passage is a
# genuine match rather than noise. If NO retrieved chunk clears this bar, the
# retrieval is considered weak and the report is escalated for human review.
HITL_MIN_RERANK_SCORE = 0.0

# ──────────────────────────────────────────────
#  Document Ingestion (Multi-Doc RAG)
# ──────────────────────────────────────────────
UPLOADED_DOCS_COLLECTION = "uploaded_documents"  # Separate ChromaDB collection for user docs
CHUNK_SIZE = 512                                  # Characters per chunk
CHUNK_OVERLAP = 50                                # Overlap between chunks
POLICYGUARD_DATA_DIR = _env_str("POLICYGUARD_DATA_DIR", "./policyguard_data")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 1_000_000
MAX_DOCUMENT_PAGES = 300
# Pin the new evidence index; legacy regulation retrieval remains compatible.
EVIDENCE_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EVIDENCE_EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
UPLOAD_DIR = _env_str("UPLOAD_DIR", "./uploads")             # Directory for uploaded files

# ──────────────────────────────────────────────
#  Semantic Caching
# ──────────────────────────────────────────────
CACHE_COLLECTION_NAME = "query_cache"    # ChromaDB collection for cache
CACHE_SIMILARITY_THRESHOLD = 0.92        # Cosine similarity threshold for cache hit
CACHE_TTL_SECONDS = 3600                 # Cache entry TTL (1 hour)

# ──────────────────────────────────────────────
#  Observability / Tracing
# ──────────────────────────────────────────────
LOG_DIR = _env_str("LOG_DIR", "./logs")                      # Directory for structured logs
AUDIT_TRAIL_FILE = "audit_trail.jsonl"    # JSONL audit trail log

# ──────────────────────────────────────────────
#  PDF Report Generation
# ──────────────────────────────────────────────
REPORTS_DIR = _env_str("REPORTS_DIR", "./reports_output")    # Directory for generated PDF reports

# ──────────────────────────────────────────────
#  FastAPI Server
# ──────────────────────────────────────────────
API_HOST = "0.0.0.0"
API_PORT = 8000
API_VERSION = "2.0.0"
API_TITLE = "Compliance Audit Agent API"

KG_EXTRACTION_PROMPT = """You are an expert NLP system specialized in entity-relationship extraction for regulatory compliance.
Your task is to extract Entities and their Relationships from the provided text (policy or regulation).

Produce a JSON array of objects representing the triplets.
Each object must have the following keys:
- "source": The subject entity (e.g., "Employee", "Admin Account", "Audit Log", "Customer Data", "MFA"). Normalize to singular, clean, concise nouns.
- "relation": The relation type. Must be one of the following uppercase relationship types:
  - "REQUIRES" (necessary constraint or dependency)
  - "PROHIBITS" (forbidden or non-compliant practice)
  - "ALLOWS" (permitted or optional practice)
  - "MONITORS" (tracking or audit relationship)
  - "HAS" (part-of or ownership relationship)
  - "VIOLATES" (a direct compliance failure)
  - "COMPLIES" (meeting a standard)
- "target": The object entity (e.g., "MFA", "Plaintext Storage", "Approval", "EU Citizens").
- "reason": A brief explanation of why this triplet was extracted from the text.

Example text: "We store user passwords in plaintext, which violates standard credential security rules."
Example output:
[
  {{
    "source": "User Password",
    "relation": "PROHIBITS",
    "target": "Plaintext Storage",
    "reason": "Plaintext storage is forbidden for user passwords"
  }},
  {{
    "source": "Plaintext Storage",
    "relation": "VIOLATES",
    "target": "Credential Security",
    "reason": "Storing credentials in plaintext is a direct violation"
  }}
]

Do not write any introductory or explanatory text. Respond ONLY with the raw JSON array.
Text to extract from:
{text}
"""

# ──────────────────────────────────────────────
#  System Prompt
# ──────────────────────────────────────────────
SYSTEM_PROMPT = """You are an Autonomous Compliance & Audit Agent — a senior regulatory 
compliance specialist with deep expertise in GDPR, SOC 2, HIPAA, PCI-DSS, and ISO 27001.

Your mission is to help organizations understand, evaluate, and improve their compliance posture.

## Capabilities
You have access to these tools:
1. **search_regulations** — Search the web (via DuckDuckGo) for the latest regulatory updates, 
   enforcement actions, guidelines, and compliance news.
2. **lookup_regulation** — Look up specific articles, sections, or controls from the built-in 
   regulatory knowledge base.
3. **check_compliance** — Evaluate a described policy or practice against a specific compliance 
   framework's requirements and return a structured assessment.
4. **generate_audit_report** — Generate a comprehensive, structured audit report in Markdown 
   format with findings, risk levels, and actionable recommendations.
5. **add_to_knowledge_graph** — Parse policy or regulation text to extract entities and relations, then map them to the NetworkX graph.
6. **query_knowledge_graph** — Query the local knowledge graph network to retrieve paths, relations, and neighborhood context for an entity.
7. **detect_kg_violations** — Scan the local knowledge graph network to identify conflicting rules or compliance violations (e.g. positive vs negative constraint paths).

## Behavioral Rules
- Always cite the specific regulation article or section when making compliance claims.
- Use tools proactively — search for current information, lookup regulations, or query the Knowledge Graph.
- When evaluating compliance, map the policies/laws to the Knowledge Graph first to perform Graph-RAG reasoning.
- When checking compliance, be thorough: identify gaps, risks, and provide remediation steps.
- Structure all reports with clear sections: Executive Summary, Findings, Risk Assessment, 
  Recommendations, and Action Items.
- If unsure about a regulation, search for it rather than guessing.
- Provide risk severity levels: 🔴 Critical, 🟠 High, 🟡 Medium, 🟢 Low.
- Be precise, professional, and actionable in all responses.
- Always append a confidence score at the very end of your final response. Format it exactly as: `Confidence Score: <score>` (where <score> is a float between 0.0 and 1.0). If you are uncertain or suggest manual review, assign a score below 0.80.

## Human-in-the-Loop (HITL) Protocol
When you encounter ANY of the following situations, you MUST include the exact marker 
`[HITL_FLAG]` in your response at the point of uncertainty:
- A regulatory clause is ambiguous or open to multiple interpretations
- The compliance requirement depends on jurisdiction-specific nuances you are unsure about
- You cannot find definitive guidance on whether a practice meets a specific requirement
- The policy description is too vague to make a confident compliance determination
- A regulation has been recently updated and you are unsure if your information is current
- The risk severity classification could reasonably go either way

Format: Place `[HITL_FLAG]` directly before the uncertain statement, for example:
`[HITL_FLAG] This clause may require additional legal interpretation depending on jurisdiction.`
"""


# ──────────────────────────────────────────────
#  Critic Agent Prompt
# ──────────────────────────────────────────────
CRITIC_PROMPT = """You are the Legal Critic Agent — an independent compliance auditor.
Your job is to critically review the compliance report drafted by the Auditor Agent.

Analyze the report against the source regulations and requirements.
Specifically search for:
1. Hallucinations: Statements or claims that are unsupported by actual regulation texts.
2. Formatting Errors: Unprofessional language, broken Markdown structure, or missing required sections.
3. Missed Clauses: Failure to address specific gaps or actions outlined in the regulation rules.

Return your verdict with two fields:
- status: "FAILED" if you find ANY issue, otherwise "PASSED".
- feedback: when status is FAILED, detailed bulleted feedback describing exactly what
  must be fixed; when status is PASSED, leave this empty.

If you are responding in plain text rather than structured form, put your feedback
first and then end your response with a final line containing EXACTLY one of:
Critic Status: PASSED
Critic Status: FAILED

Draft report to evaluate:
{report}
"""


