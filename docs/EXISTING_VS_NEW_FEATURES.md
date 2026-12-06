# PolicyGuard AI — existing work versus new contributions

Baseline: commit `37c1d28d2415ca07e1f096b917f472da3906e33f`, inspected on 9 October 2026. **Phase 1 foundation is now implemented in the working tree on `codex/development-2026-10-09`.** The original contribution map below records the Phase 0 plan; the delivered work is listed separately. Later agent/review/evaluation contributions remain planned. Do not present inherited features or planned work as newly delivered semester work.

## Actual Phase 1 additions

| Delivered contribution | Implementation |
| --- | --- |
| Typed immutable versions, original-byte preservation, exact character citations | `domain/evidence.py`, `storage/evidence.py` |
| Bounded TXT/PDF/DOCX extraction, real page/paragraph/table locations, deduplication | `rag/extraction.py`, extended `rag/document_ingestor.py` |
| Twelve official-source-matched historical Article 13 excerpts, explanations and explicit human-review-pending status | `data/references/`, `rag/reference_catalog.py` |
| Selected-document/framework retrieval and persistent embedding/retrieval caches | `rag/evidence_index.py`, `rag/evidence_service.py` |
| Upload/version/download/evidence API and focused document workspace | `api/routes/documents.py`, `api/routes/evidence.py`, `ui/documents.py` |
| Existing uploaded chunks accessible separately as legacy unversioned material | `rag/legacy_documents.py`, `tools.py` |
| API reranking once with requested result count; unsafe audit-answer cache disabled | `api/routes/search.py`, `vector_store.py`, `rag/reranker.py`, `api/routes/audit.py` |
| Temporary test stores, invariants/API/UI tests and real-model smoke script | `tests/conftest.py`, `tests/test_evidence_*.py`, `scripts/evidence_smoke.py` |

The old ingestion internals were replaced because they discarded original bytes and had no immutable version/span identities. Existing integer-returning ingestion entry points remain through adapters; extraction libraries, Chroma, MiniLM, FastAPI and Streamlit are reused. No new LLM roles, repair workflow or benchmark results are claimed. See [Phase 1](PHASE_1_FOUNDATION.md) for verification and limitations.

## Contribution map

| Capability | Inherited implementation | Phase 0 evidence / limit | Planned PolicyGuard contribution |
| --- | --- | --- | --- |
| LangGraph orchestration | `agent.py`: auditor, tools, critic, human gatekeeper | Graph and routing tests pass; lifecycle flaws reproduced | Typed five-role evidence workflow, per-audit state, explicit budgets |
| LLM providers | `llm_factory.py`: Ollama/Gemini | Constructors tested; real 3B readiness inference passed | Local-only default workflow, deadlines, validated structured outputs, call/token accounting |
| Policy extraction | LLM-to-KG triplets in `tools.py` | Mocked extraction tests pass; not a policy statement schema | Separate extractor role with source-located statements |
| Reference material | `regulations.py`: 39 hand-written summaries, five frameworks | Counts verified; source provenance/legal accuracy not verified | One 10–15 requirement catalog with manually verified official evidence and labeled explanations |
| Dense retrieval | Chroma + MiniLM in `vector_store.py` | Real retrieval/indexing tests pass | Framework/version isolation, stable evidence handles, deterministic validation |
| Cross-encoder | `rag/reranker.py` | Real reranking test passes; API double-rerank bug found | One bounded reranking stage; explicit score semantics and failure states |
| Upload extraction | `rag/document_ingestor.py`: TXT/PDF/DOCX | TXT exercised; PDF/DOCX code inspected only; duplicate/empty bugs reproduced | Original archive, typed extraction outcomes, stable spans, content/version deduplication |
| Evidence display | Filename/page text in upload search; section names in regulation tools | No source-to-finding validation or exact citation object | Clickable/traceable policy and reference passages tied to immutable IDs |
| Audit findings | Free-text auditor, `check_compliance` context and Markdown report | No validated four-category schema or quality benchmark | SUPPORTED/CONFLICTING/MISSING/UNCLEAR, reasoning and uncertainty |
| Critic | `CriticVerdict`, separate model call and feedback loop | Fail-open behavior reproduced; no original evidence supplied | Evidence-aware critic, NEEDS_REVIEW on invalid/uncertain output, one retry maximum initially |
| Human review | Streamlit edits/approves whole draft; LangGraph interrupts | Initial render tested; automatic resume/approval carryover reproduced with stub nodes | Persistent clause-level accept/edit/reject, audit-scoped decisions and optimistic version checks |
| Policy improvement | Generic remediation text/placeholder recommendations | No repair proposal model or patch application | Separate repair writer, validated proposals and human-controlled application |
| Explanations | General auditor prose | No separate evidence-constrained role | Explanation agent; optional Roman Urdu after core validation |
| Versions/re-audit | No document version registry | Missing in inspected code | Immutable originals, child revisions, before/after diff and linked re-audits |
| Persistence | Chroma, SQLite checkpoints, NetworkX JSON | Component tests pass; no durable structured product history | Relational document/audit/review metadata alongside existing graph checkpoints |
| Semantic cache | Query/answer TTL cache in API | Put/get tests pass; no scope/version keys | Embedding deduplication and version-aware retrieval cache; safe answer caching only if justified |
| Knowledge graph | NetworkX extraction/neighborhood/conflict tools | Persistence/conflict tests pass | Preserve as optional inherited feature, add provenance/isolation only if needed |
| REST API | Health/search/documents/KG/audit routes | Basic routes pass; audit response drops human-review status | Shared service with explicit version/audit/review IDs and typed outcomes |
| Streamlit UI | Four tabs: reports, KG, documents, metrics | Initial AppTest render passed; no visual/end-to-end audit QA | Review workspace covering the complete upload-to-re-audit flow |
| Reports | Markdown template, regex-to-PDF adapter, fpdf2 | ASCII byte test passes; Unicode/risk bugs reproduced | Export structured evidence, decisions, versions and honest uncertainty without heuristics |
| Observability | ContextVar JSONL traces, process-local metrics | Counter tests pass; async timing and wiring incomplete | Actual per-audit latencies/calls/tokens/cache/failures, persistent measurements |
| Evaluation | pytest regression suite only | 114 tests passed; no benchmark cases/results | 20 development + 40 held-out reviewable cases, A/B/C runs and explicit metric rubrics |
| Packaging | requirements, Dockerfile, Compose, env templates | pip-check passes in existing venv; clean install/Docker untested | Reproducible zero-cost local setup; fix packaging mismatches without gratuitous rewrites |
| Security | Ignored `.env`, extension checks, some explicit errors | Source review only, no penetration test | Untrusted evidence boundaries, file/resource limits, confined storage, redacted logs |

## Actual Phase 0 additions

| Artifact | Contribution delivered |
| --- | --- |
| `docs/PHASE_0_BASELINE.md` | Repository/environment baseline, executed results, defects and limitations |
| `docs/ARCHITECTURE.md` | Code-mapped existing architecture and clearly separated proposed design |
| `docs/IMPLEMENTATION_ROADMAP.md` | Sequential phases, code touchpoints, acceptance gates and evaluation design |
| This file | Attribution boundary between existing functionality and future semester contributions |

Disposable diagnostics under ignored `logs/phase0-baseline/` establish the observations. They are not an implemented evaluation pipeline, new application tests, or user-facing features. No fixes or agent-role additions were made in Phase 0.

## How to maintain this record

For each approved phase, record the actual files/commit, tests that ran, live-model demonstrations, measured results and limitations. Move a row from planned to implemented only after its acceptance criteria pass. Preserve baseline defect IDs so improvements can be traced to a concrete problem.

Academic claims should distinguish:

- An inherited implementation reused with credit.
- A new implementation or substantive reliability improvement.
- A mock-based regression test versus a real-model experiment.
- A synthetic label versus a human-reviewed annotation.
- Citation existence versus evidence support versus organizational implementation.
- A planned optimization versus a measured improvement with a comparable baseline.

PolicyGuard AI is intended as a document-review assistant. Neither the baseline application nor a revised policy document constitutes legal compliance certification.
