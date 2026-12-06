# PolicyGuard AI — architecture assessment

This document describes the code at commit `37c1d28`, inspected on 9 October 2026, followed by a **proposed** extension. Proposed components are not implemented in Phase 0. Verification details and defects are in [PHASE_0_BASELINE.md](PHASE_0_BASELINE.md).

Phase 1 update: the document/evidence foundation is now implemented; the historical assessment below remains unchanged. Its current flow is `UI/API -> bounded extraction -> immutable SQLite metadata + original archive -> scoped Chroma retrieval -> exact citation validation`. See [PHASE_1_FOUNDATION.md](PHASE_1_FOUNDATION.md). LangGraph auditing, critic/review repairs and evaluation remain later-phase work.

## Existing project structure

```text
compliance-audit-agent/
  agent.py                     LangGraph nodes, state, runners, HITL helpers
  tools.py                     Eight LangChain tools and shared KG instance
  config.py                    Settings, project .env loading, prompts
  llm_factory.py               Ollama/Gemini creation and readiness checks
  main.py                      Interactive CLI
  app.py                       Streamlit application, report parsing, UI
  regulations.py               39 built-in summaries across five frameworks
  vector_store.py              Regulation collection and two-stage retrieval
  kg_store.py                  NetworkX MultiDiGraph and JSON persistence
  knowledge_graph.json         Tracked initial/runtime graph data
  rag/
    document_ingestor.py       PDF/DOCX/TXT extraction, chunks, uploaded index
    cache.py                   Semantic query/answer cache with TTL
    reranker.py                Optional MiniLM cross-encoder
    __init__.py
  api/
    server.py                 FastAPI app, CORS, routers, LLM error handler
    schemas.py                Request/response Pydantic models
    routes/
      audit.py                Query -> answer cache -> graph -> response
      documents.py            Multipart ingestion and document listing
      search.py               Regulation search endpoint
      knowledge_graph.py      KG query, counts and conflict inspection
      health.py               Provider, vector and KG status
      __init__.py
    __init__.py
  reports/
    pdf_generator.py          fpdf2 report renderer
    __init__.py
  observability/
    metrics.py                In-memory synchronized counters/latencies
    tracing.py                ContextVar trace ID and JSONL decorator
    __init__.py
  tests/
    conftest.py, __init__.py, sample_policy.txt
    test_api_and_features.py, test_critic.py, test_hitl.py
    test_hitl_detection.py, test_kg.py, test_kg_extraction.py
    test_llm_factory.py, test_rag_pipeline.py
    test_report_tool_tolerance.py, test_tool_call_recovery.py
  requirements.txt, pytest.ini
  Dockerfile, docker-compose.yml, .dockerignore
  .gitignore, .env.example, .streamlit/config.toml, README.md
  docs/                       New Phase 0 documentation only
```

Local non-source state includes `.env`, `venv/`, `chroma_db/`, `checkpoints.db`, `logs/`, `__pycache__/`, `.pytest_cache/`, `.claude/` and `.git/`. Five pre-existing untracked demonstration/document files are enumerated in the baseline; their contents were not used as audit inputs. No separate evaluation directory or implementation package was found.

## Entry points and service boundaries

| Entry point | Invocation | Current behavior |
| --- | --- | --- |
| Streamlit | `venv\Scripts\python.exe -m streamlit run app.py` | Calls agent/storage functions directly; does not call the FastAPI service |
| FastAPI | `venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8000` | Exposes REST routes; audit route uses a fresh graph thread per request |
| CLI | `venv\Scripts\python.exe main.py` | Maintains interactive history plus a fixed checkpoint thread |
| Python callers | `run_agent`, `run_agent_with_events` | Direct graph execution; the latter collects node events and supports implicit resume |
| Docker image | Dockerfile default command | Starts Streamlit on 8501; Compose currently fails to override this for its API service |

Running UI and API together creates separate Python processes, singleton instances and metric counters. They can point at the same filesystem state but do not share an in-memory service. This matters for concurrent KG writes, caches, session ownership and dashboard telemetry.

## Existing graph and LLM roles

```mermaid
flowchart TD
    S([START]) --> A[agent: tool-calling auditor]
    A -->|tool calls| T[tools: eight LangChain tools]
    T --> A
    A -->|draft without tool calls| C[critic: second model call]
    C -->|FAILED and auditor iterations below 3| A
    C -->|needs review or final FAILED| H[interrupt before human_gatekeeper]
    C -->|otherwise| E([END])
    H -->|resume| G[human_gatekeeper sets approval true]
    G --> E
```

`ComplianceState` stores messages with `add_messages`, self-reported confidence, `requires_human_review`, `human_approved`, auditor `iterations`, critic feedback and critic status. It has no document/version ID, requirement IDs, validated finding collection, evidence bundle, repair proposals or measurement record.

There are **two named LLM graph roles**, plus a separate LLM invocation inside the KG extraction tool. Tool execution and human gatekeeping are not additional LLM agents. The current design therefore is not the requested five-role policy-auditing pipeline.

- Auditor: tool-bound client from `get_chat_model`; default temperature 0.1, context 8192, maximum 512 generated tokens. Its cache stores client objects, not answers.
- Critic: separate cached client, temperature 0, context 4096, maximum 150 tokens. Uses `CriticVerdict(PASSED|FAILED)`, then a second plain-text call if structured output fails. No reliable `NEEDS_REVIEW` verdict exists.
- KG extraction: new client, temperature 0, text-to-JSON-triplets prompt; checks list shape and required values but not a full typed citation schema.
- Provider factory: local Ollama default and optional hosted Gemini. Readiness for Ollama probes tags; Gemini checks key presence, not successful remote authentication. Model requests lack a configured end-to-end application deadline.

The graph's tool loop is real, but `iterations` counts auditor calls, including tool selection; it is not a critic retry counter. Shared SQLite state can outlive UI resets. Approval and report suppression are not scoped to an individual audit, which the baseline lifecycle probe demonstrated.

## Tools and retrieval flow

| Tool | Actual responsibility |
| --- | --- |
| `search_regulations` | DuckDuckGo snippets and URLs, with retry; no authoritative-source restriction |
| `lookup_regulation` | Built-in title/summary lookup, with semantic fallback |
| `check_compliance` | Fetches matching summaries and returns analysis instructions to the auditor |
| `generate_audit_report` | Formats supplied fields in a Markdown template; does not validate findings |
| `add_to_knowledge_graph` | LLM triplet extraction and JSON-backed graph updates |
| `query_knowledge_graph` | Neighborhood or substring lookup |
| `detect_kg_violations` | Symbolic direct/indirect graph conflict detection |
| `search_uploaded_documents` | Global top-five uploaded chunks, rendered as text with filename/page |

The system prompt lists seven tools, although eight are bound. Uploaded document search exists but is optional model behavior; there is no mandatory selected-document audit flow.

```mermaid
flowchart LR
    R[regulations.py summaries] --> V[Chroma compliance_regulations]
    U[PDF / DOCX / TXT bytes] --> X[extract text]
    X --> K[512-character chunks, overlap 50]
    K --> D[Chroma uploaded_documents]
    Q[Query] --> V
    V --> N[20 dense candidates]
    N --> CE[MiniLM cross-encoder, top 5]
    CE --> A[Auditor context]
    Q --> D
    D --> A
    Q --> CACHE[Chroma query_cache: API only]
    CACHE --> ANSWER[Cached answer or graph invocation]
```

The regulation collection stores one entry per summary, with framework/section/title metadata and deterministic composite IDs. It bootstraps only if empty. Uploaded chunks use UUID-suffixed IDs and filename/page/chunk/type metadata; retrieval omits the chunk ID. Document retrieval has no document/version filter and does not rerank.

PDF extraction keeps page numbers; DOCX flattens nonempty paragraphs and labels them page 1; TXT decodes UTF-8 with replacement. Original bytes, character offsets, paragraph/table locations, source hashes and versions are not retained. Repeat uploads create duplicate embeddings. Missing OCR/table extraction must be explicit limitations, not empty successful audits.

The semantic answer cache embeds query text, selects one nearest match and checks a one-hour TTL. It is not a version-aware retrieval cache or document embedding cache. The UI shows cache statistics but does not use the API answer-cache path for its audits.

## Persistence and observability

| Store | Configuration / default | Stored information | Missing boundary |
| --- | --- | --- | --- |
| Chroma | `CHROMA_DIR` / `./chroma_db` | Regulation summaries, upload chunks, cached query/answers | Document/framework revisions, source authority, ownership |
| SQLite SqliteSaver | `CHECKPOINT_DB` / `./checkpoints.db` | Graph messages and checkpoint state by thread | Structured document/audit/review records and approval transactions |
| NetworkX JSON | `KG_FILE` / `knowledge_graph.json` | Normalized entities, relation edges, arbitrary metadata | Atomic multi-process writes, per-version isolation, trustworthy source anchors |
| JSONL traces | `LOG_DIR` / `./logs` | Decorated function start/completion/error and argument summaries | Correct async spans, comprehensive node/tool coverage, redaction |
| Metrics singleton | Process memory | Manually recorded latency/count/cache/rerank data | Per-audit persistence, LLM calls/tokens, failures, median/p95 |
| Streamlit session | Browser session memory plus checkpoint thread ID | Display history, pending draft and UI flags | Durable discoverable review/version history |

SQLite is currently a graph checkpoint mechanism, not the product's relational audit database. A checkpoint does not by itself establish an immutable reviewed report or a preserved original document.

## Reporting

`generate_audit_report` returns a Markdown template containing findings, a generic severity legend, placeholder actions and a generic methodology. Streamlit exports this text and reparses it using regex/keywords into the dictionary expected by fpdf2. PDF creation succeeds for the ASCII test fixture, but exact evidence links are absent and Unicode/risk parsing defects were reproduced. Future reports should render the same validated audit record used by the UI, without reconstructing meaning from Markdown.

## Proposed extension — not implemented

Keep Python, FastAPI, Streamlit, LangGraph, Chroma, MiniLM, SQLite and Ollama. Add small modules around the existing seams instead of replacing the application wholesale:

1. **Document/evidence service:** immutable originals; `document_id`, `version_id`, content hash; extracted spans and stable `source_id`/`chunk_id`; framework requirement records with official versus explanatory versus illustrative provenance. SQLite owns metadata, Chroma stores derived embeddings, filesystem stores original/revised bytes under generated names.
2. **Typed audit service:** one shared entry point used by API, UI and CLI; audit ID, immutable evidence bundle, input version, framework version, model/prompt settings, findings and measurements.
3. **Five sequential LLM roles:** policy extractor -> auditor -> evidence critic -> repair writer -> explanation agent. The critic also verifies repair proposals using the same role. Typed validators are ordinary code, not extra “agents.” One local model is reused sequentially.
4. **Human review service:** accept/edit/reject proposals with expected base-version checks; preserve rejection history; create a child revision only on explicit approval. Re-audit creates a new linked audit. An unverified repair remains proposed text.
5. **Evaluation/report services:** use the same structured records for benchmarks, UI, Markdown and PDF. Record failures and cache behavior instead of manufacturing success summaries.

```mermaid
flowchart TD
    O[Immutable original + version registry] --> EX[LLM policy extractor]
    F[Verified scoped framework] --> RET[Version-scoped retrieval]
    EX --> RET
    RET --> AU[LLM auditor]
    AU --> V[Deterministic citation/source checks]
    V --> CR[LLM evidence critic]
    CR -->|supported proposal needed| RW[LLM repair writer]
    RW --> RV[Source checks + critic review of repair]
    CR --> EA[LLM explanation agent]
    RV --> EA
    EA --> HR[Human accept / edit / reject]
    HR -->|approved text only| NV[New document version]
    NV --> RA[New linked audit]
```

Verification status (`VERIFIED`, `NEEDS_REVIEW`, `REJECTED` as a proposed design) must be separate from finding category (`SUPPORTED`, `CONFLICTING`, `MISSING`, `UNCLEAR`). “MISSING” requires a defined requirement and document search scope; a single poor retrieval hit is insufficient. Verified citations mean the cited passages exist; substantive support still requires reasoning and human evaluation.

Keep KG as an optional existing feature; do not force every audit through it or treat inferred graph conflicts as authoritative requirements. Defer more frameworks, 8B benchmarking, OCR and optional Roman Urdu until the core 3B evidence/review workflow is reliable. See the [phase gates and acceptance criteria](IMPLEMENTATION_ROADMAP.md).
