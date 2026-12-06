# PolicyGuard AI — Phase 0 baseline

Assessment date: 9 October 2026 (Asia/Karachi). Scope: inspection, baseline tests, startup checks, and planning only. **Phase 1 has not started.**

## Repository and preservation

- Repository: <https://github.com/Bilal191919/langgraph-compliance-audit-agent>
- Working directory: `C:\Users\hafiz\OneDrive\Desktop\gen ai\compliance-audit-agent`
- Branch: `codex/development-2026-10-09`.
- Baseline commit: `37c1d28d2415ca07e1f096b917f472da3906e33f` (`Update README.md`).
- Existing tracked application code, requirements, tests, original documents, `.env`, Chroma store, checkpoint database, and knowledge graph were not edited by this assessment.
- Five pre-existing untracked items were preserved: `LINKEDIN_POST.md`, `Superior_University_ACM_Chapter_Chartering_Procedure.docx`, `compliance-auditor-demo.gif`, `compliance-auditor-demo.mp4`, and `run_demo.bat`.
- New deliverables are the four Markdown files in `docs/`. Diagnostic scripts, logs, XML test results, and isolated stores are under the already-ignored `logs/phase0-baseline/`; they are not new application functionality.
- No dependency installation, model download, code commit, push, or deployment was performed. No applicable `AGENTS.md` was found in the inspected project/ancestor locations.

Evidence labels used below:

- **Executed:** observed during this assessment, with the named limits.
- **Code-confirmed:** directly visible in source; the full runtime scenario may not have been exercised.
- **Untested:** not established by this assessment.
- **Planned:** a future contribution, not present functionality.

## Environment

The existing `venv\Scripts\python.exe` runs Python **3.13.3**. Its `pyvenv.cfg` still records the old Antigravity repository path; direct interpreter invocation works in the selected folder. Activation scripts/console launchers after relocation were not verified. Prefer `python -m ...` through this interpreter until environment reproduction is addressed.

The restricted shell initially denied Python execution. The same interpreter worked through approved host execution. This was an execution-environment restriction, not evidence of a broken virtual environment. Some sandbox Git commands also warn about an inaccessible global ignore file; per-command `safe.directory` was used without changing global Git configuration.

`python -m pip check` returned **No broken requirements found**. This verifies installed package metadata, not a clean installation from `requirements.txt`.

| Installed package | Observed version |
| --- | --- |
| langgraph | 1.2.6 |
| langgraph-checkpoint-sqlite | 3.1.0 |
| langchain-core / langchain-ollama | 1.4.8 / 1.1.0 |
| chromadb | 1.5.9 |
| sentence-transformers / torch | 5.6.0 / 2.12.1 |
| fastapi / streamlit | 0.139.0 / 1.58.0 |
| pydantic / fpdf2 | 2.13.4 / 2.8.7 |
| pytest | 9.1.1 |
| ddgs / duckduckgo-search | 9.14.4 / 8.1.1 |

Ollama **0.35.0** answered `/api/tags`. Both requested models are installed: `llama3.2:3b` (Q4_K_M, approximately 2.0 GB) and `llama3.1:8b` (Q4_K_M, approximately 4.9 GB). Other installed models were not used. Cached MiniLM embeddings and the cross-encoder were available and exercised with Hugging Face offline mode enabled.

One real local `llama3.2:3b` HTTP chat call returned `READY`, with `done=true`, 30 prompt tokens and 2 generated tokens reported by Ollama. Observed wall time was **10.657 seconds**, including a reported model load duration of about **9.059 seconds**. Settings: temperature 0, context 1024, maximum 16 generated tokens, HTTP connect/read timeouts 5/90 seconds, `keep_alive=0`. This is a readiness smoke check, **not an audit latency benchmark or quality measurement**. The 8B model was listed but not loaded or benchmarked.

All application diagnostics explicitly used process-local `LLM_PROVIDER=ollama` and `OLLAMA_MODEL=llama3.2:3b`; existing `.env` settings were not changed or disclosed. No hosted-model inference was requested. Hardware peak RAM/CPU use and six-week workload capacity were not measured.

## Test and startup results

| Check | Result | What it establishes / limitation |
| --- | --- | --- |
| Existing pytest suite, including the slow reranker test | **114 passed, 11 warnings, 69.59 s** | Real local embedding/reranking tests plus mocked agent/provider logic; not a live full-audit quality evaluation |
| Parse project Python sources | **39 files parsed successfully** | Syntax only; excludes venv and disposable diagnostics |
| Installed dependency metadata | Passed | No clean-install or lockfile reproduction tested |
| FastAPI root and OpenAPI through TestClient | HTTP 200 | Application import/routing/schema generation |
| Uvicorn localhost startup | HTTP 200 from `/` | Actual server boot; diagnostic process stopped afterward |
| Existing API tests | Passed | Health, search, document listing and KG; existing suite has no POST `/audit` test |
| POST `/api/v1/audit` with a stubbed pending-review result | HTTP 200 | Route executes in the installed FastAPI version, but omits review status from its response |
| CLI startup followed by `quit` | Exit 0, agent initialized | No live CLI audit or human-review interaction |
| Streamlit `AppTest` initial render | No exceptions or displayed errors; four tabs rendered | Initial application execution; no browser visual QA or complete interaction workflow |
| Ollama model discovery and one inference | Passed | Local 3B generation is available; graph/tool-calling quality remains untested |
| Unicode PDF probe | **Failed: `FPDFUnicodeEncodingException`** | Emoji in a synthetic executive summary is unsupported by the Helvetica font |
| Docker/Compose boot, clean-machine setup | Not run | Source inspection only |

The 11 pytest warnings concern fpdf2's deprecated `ln` argument. An additional diagnostic using TestClient emitted a Starlette/httpx deprecation warning; AppTest emitted its normal bare-mode context warning. These are distinct from test failures.

Existing test coverage by module:

| Module | Tests | Main coverage |
| --- | ---: | --- |
| `test_api_and_features.py` | 10 | Basic routes, metrics API, PDF magic bytes |
| `test_critic.py` | 10 | Marker parser, unavailable LLM, empty-input behavior |
| `test_hitl.py` | 16 | Review signals and routing functions |
| `test_hitl_detection.py` | 8 | Text markers and regulation lookup |
| `test_kg.py` | 4 | Persistence, neighborhoods, graph conflicts |
| `test_kg_extraction.py` | 7 | Mocked extraction and message normalization |
| `test_llm_factory.py` | 15 | Provider construction/readiness with stubs |
| `test_rag_pipeline.py` | 12 | Real embeddings, reranking, TXT ingestion, cache |
| `test_report_tool_tolerance.py` | 7 | Report argument tolerance |
| `test_tool_call_recovery.py` | 25 | Tool recovery, report-loop suppression, content normalization |

README's count of 107 tests is stale. No evaluation dataset, benchmark runner, LLM-only/RAG/RAG-plus-critic comparison, classification metric pipeline, or human-verified label set was found.

## What already works and can be reused

1. A real LangGraph graph compiles with SQLite checkpoints and tool routing. It has auditor, tools, critic and human gatekeeper nodes. Model-unavailable errors propagate in the tested agent paths.
2. The provider factory constructs Ollama or Gemini clients. Ollama suffices for the proposed project; Gemini need not become mandatory.
3. Chroma indexing, semantic retrieval and cross-encoder reranking work with the installed cached models. Regulation indexing has stable `framework::section` IDs and does not duplicate records on repeat upserts.
4. TXT upload, embedding, document listing and search work on synthetic text. PDF and DOCX extraction implementations exist but their ingestion was not runtime-tested here.
5. NetworkX persistence and direct/indirect graph-conflict functions pass their existing tests. These are graph consistency checks, not proof of legal noncompliance.
6. Streamlit has an audit display, editable report approval, KG explorer, ingestion/search tab, metrics display and Markdown/PDF downloads. Initial rendering succeeds.
7. Markdown report generation and PDF generation for the existing ASCII fixture work. Keep the renderers while replacing heuristic data extraction and unsupported claims.

## Confirmed defects and reliability gaps

Priority here means implementation urgency, not a claim of legal severity. **P0** blocks trustworthy audit/review output; **P1** blocks a reliable workflow; **P2** is follow-up maintainability or presentation work. No fixes were applied in Phase 0.

| ID / priority | Finding and evidence | Consequence / next action |
| --- | --- | --- |
| B01 / P0 | **Executed:** `agent.py:470` accepts an unparseable critic response as `PASSED` at line 522. A stub replying “I cannot verify the supplied report.” produced `PASSED`. Empty messages also pass. | Fail closed to `NEEDS_REVIEW`; distinguish invalid, unavailable and explicitly verified responses. |
| B02 / P0 | **Code-confirmed:** critic prompt is formatted with only the draft report (`agent.py:489`, `config.py:CRITIC_PROMPT`), not the original policy or retrieved reference passages. | It cannot independently validate source support. Pass immutable evidence bundles, then validate citations deterministically. |
| B03 / P0 | **Executed with synthetic LLM nodes:** call `run_agent_with_events` twice on an interrupted thread without any approval; the second call resumes the gatekeeper and approves. A third new audit retains approval and bypasses a new review interrupt. Observed review flags: true, false, false; iterations: 1, 1, 2. See `agent.py:399`, `:540`, `:772`. | Separate new-audit and explicit-resume commands, bind approval to audit/version, reset per-run state. |
| B04 / P0 | **Executed with stubbed runner:** POST `/audit` returns pending-review text as HTTP 200 with no `requires_human_review`, `critic_status`, or resumable audit ID. `framework` is not forwarded to the runner. See `api/routes/audit.py:99`, `api/schemas.py:AuditResponse`. | Return explicit review/error states and durable audit IDs; pass validated framework scope through the actual pipeline. |
| B05 / P0 | **Code-confirmed:** API cache keys use query text only; document, framework, model and prompt versions are absent. Pending/failed-critic drafts can be cached if their text lacks “error”; cached results also omit review status. | Use evidence/version-aware keys and explicit result status, preferably disable answer caching for full audits until safe. |
| B06 / P1 | **Executed:** uploading identical filename/content twice created two chunks instead of one. IDs include random UUID suffixes (`rag/document_ingestor.py:291`). Search drops stored chunk IDs/indexes. | Stable content/version IDs, deduplicated embeddings and traceable search results are Phase 1 foundations. |
| B07 / P1 | **Executed:** whitespace-only TXT returned “Successfully ingested” with zero chunks. **Code-confirmed:** originals are not persisted; DOCX uses paragraphs only and a synthetic page 1; PDF pages are extracted without OCR. | Reject/mark no-text extraction explicitly; preserve original bytes and real location types; test tables, malformed files and scanned PDFs. |
| B08 / P0 | **Code-confirmed, existing tests enforce it:** missing retrieval returns `None`, which does not trigger review. Fallback embedding similarity is compared with cross-encoder threshold 0.0 (`agent.py:174`, `:388`). | Missing evidence must not imply approval; use score-specific thresholds and evidence sufficiency checks. Revise old tests deliberately. |
| B09 / P1 | **Executed forwarding probe:** API `rerank=false` is not passed to `ComplianceVectorStore.semantic_search`, whose default is true. When enabled, API reranks again after the store; the global reranker caps results at 5. | Exactly one retrieval/reranking owner; honor requested mode and result count. |
| B10 / P1 | **Code-confirmed:** `iterations` increments for every auditor invocation, including tool planning; critic retries use this count against literal 3. It is not “three critic retries.” `MAX_ITERATIONS=15` is unused. | Separate LLM call, tool-step and critic-retry budgets; initially allow at most one automatic critic retry. |
| B11 / P1 | **Executed:** report template with no observed issues parses to overall risk `Critical` because its generic risk legend contains that word/emoji. PDF with emoji raises an encoding exception. See `app.py:42`, `tools.py:255`, `reports/pdf_generator.py:145`. | Export validated findings directly; provide Unicode handling and visual PDF QA. Do not infer risk from a legend. |
| B12 / P1 | **Code-confirmed:** tracing decorator is synchronous around an async route. **Executed:** its “completed” record is emitted before the coroutine body and uses a different trace ID from the API response. `record_tool_call`/`record_rerank` are not wired into production call sites. UI runs bypass the API latency recorder and answer cache. | Await async functions correctly, trace actual work, and collect every LLM/tool call in a shared service. |
| B13 / P1 | **Code-confirmed:** Docker Compose `api` service inherits the Dockerfile's Streamlit command, so it has no Uvicorn command. Compose sets `CHROMA_PERSIST_DIR`, but config reads `CHROMA_DIR`; checkpoints/KG remain in container `/tmp`. | Fix before any container demo; Docker runtime behavior remains untested. Verify model seeding, volume ownership and healthcheck tooling too. |
| B14 / P1 | **Code-confirmed:** code imports `ddgs`, requirements declare `duckduckgo-search`. Installed environment happens to have both. Requirements use broad minimum versions, without a lock. | Reproduce a clean local install, declare actual imports and capture a tested dependency set. Do not assume pip-check proves reproducibility. |
| B15 / P1 | **Code-confirmed:** graph runners preserve history/state; “Clear Dashboard” does not change thread ID or clear checkpoints; CLI also uses a fixed thread ID. Repeated report suppression can reuse a previous report in the same history. | Deliberate session versus audit boundaries; no stale report/approval reuse across policies. |

Other code-confirmed limitations:

- `parse_critic_status` uses substring `rfind`, despite its “anchored” description. The probe `Critic Status: PASSED_WITHOUT_CHECKING` is accepted as `PASSED`.
- Cache/vector similarity uses `1 - distance/2`, a rescaled similarity. A configured threshold 0.92 corresponds to raw cosine 0.84, not cosine 0.92. Document and calibrate the intended scale.
- Regulation bootstrap only indexes when count is zero; corpus edits do not invalidate an existing nonempty index. Repeated explicit upsert prevents duplicate rows but is not an embedding cache.
- `check_compliance` builds retrieval context and instructions, not validated finding objects. It filters a global top-k after retrieval rather than retrieving within the chosen framework.
- Generic workflow exceptions can become normal error-text results in `run_agent_with_events`; only `LLMUnavailableError` is consistently raised. Tool failures are often ordinary strings.
- Main model output is capped at 512 tokens; critic at 150. KG extraction has no explicit output cap. Model construction specifies no application-level inference deadline; recursion limits do not bound one hung invocation.
- PDF finding descriptions are truncated to 120 characters in fixed-height rows. ASCII PDF byte tests do not establish visual layout or fidelity.
- The report template always declares “Completed” and lists web search as methodology even when no web search was observed; recommendations/action items can remain placeholders.
- Metrics contain process-local averages/min/max/counts, not persistent per-audit token counts, failure rates, median or p95. Dashboard status text claims Ollama is connected without probing it.
- KG JSON load/save failures are printed and swallowed; writes are not atomic or synchronized between processes. Shared entity names merge information from unrelated documents. Metadata lacks versioned source anchors.

## Security and data handling assessment

These are source-review findings, not a penetration test:

- API validates filename extensions and nonempty bytes but reads the complete upload without an application size limit; it does not verify file signatures or decompression/resource limits. Streamlit advertises 200 MB, which is not an API-wide enforcement rule.
- Uploaded bytes are currently ingested in memory rather than saved using a user-supplied path; no direct filename-to-filesystem traversal sink was found in that route. Future original storage must use generated IDs, confined paths and size limits.
- Document/retrieval text is interpolated into prompts/tool outputs without an explicit untrusted-data boundary or citation allowlist. Prompt-injection success was not tested. Live web search is an additional untrusted and externally visible query path.
- API has no authentication or ownership boundaries, permissive CORS, and a default bind address of `0.0.0.0`. Keep the academic demo on localhost until access controls are deliberately designed.
- API raw exceptions and trace argument summaries may reveal document content or internal details. Define redaction and retention before handling sensitive policies.
- `.env` is ignored by both Git and Docker; the code reads the key from the environment. This does not establish that all Git history is secret-free. No historical secret scan was performed, and secret values were not copied into this report.
- `knowledge_graph.json` is tracked and runtime-mutable. `uploads/` is absent from `.gitignore` although present in `.dockerignore`; configure safe storage and ignore rules before persisting originals.
- A policy edit is only a proposed textual change. It is never evidence that an organization implemented a control. This boundary must appear in the future UI and reports.

## Missing target functionality

The application has no versioned document registry, immutable original archive, normalized policy statement schema, four-category finding schema, exact quote/offset validation, verified small reference corpus, separate repair/explanation roles, clause-level review decisions, revised-document creation, re-audit links, durable structured audit/review history, or reproducible evaluation pipeline.

The built-in corpus contains **39 summaries**: GDPR 10, SOC 2 10, HIPAA 5, PCI-DSS 7 and ISO 27001 7. It lacks official source URLs, edition/version, access dates and exact authoritative passages. Counted entries are not verified legal requirements. Legal accuracy/completeness was not assessed. An attempt to access the official EUR-Lex GDPR source encountered a JavaScript/bot verification page; no official requirements were imported or certified during Phase 0.

## Reproduction and evidence

Run from the repository root using PowerShell. Use a new diagnostic directory for each rerun; never aim these paths at original data.

```powershell
$runDir = Join-Path (Get-Location) ('logs\phase0-rerun-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $runDir | Out-Null
$env:LLM_PROVIDER = 'ollama'
$env:OLLAMA_MODEL = 'llama3.2:3b'
$env:OLLAMA_BASE_URL = 'http://localhost:11434'
$env:CHROMA_DIR = Join-Path $runDir 'chroma'
$env:CHECKPOINT_DB = Join-Path $runDir 'checkpoints.db'
$env:KG_FILE = Join-Path $runDir 'knowledge_graph.json'
$env:LOG_DIR = Join-Path $runDir 'traces'
$env:UPLOAD_DIR = Join-Path $runDir 'uploads'
$env:REPORTS_DIR = Join-Path $runDir 'reports'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:ANONYMIZED_TELEMETRY = 'False'
$env:PYTHONIOENCODING = 'utf-8'
& .\venv\Scripts\python.exe -m pip check
& .\venv\Scripts\python.exe -m pytest -q --tb=short --junitxml="$runDir\pytest.xml"
```

The original run's command did not explicitly override `OLLAMA_BASE_URL`; discovery and the separate inference smoke used localhost. The reproducible command above explicitly pins localhost. Offline flags require models already cached. Test markers do not cleanly isolate all model-dependent tests; do not assume `-m 'not slow'` avoids model loading. `tests/test_kg.py` writes/deletes a fixed `test_knowledge_graph.json` in the working directory, so check that no valuable file has that name before rerunning the legacy suite.

Local evidence files (ignored, not distributed by a normal clone):

- `logs/phase0-baseline/pytest.txt` and `pytest.xml` — original full-suite output.
- `logs/phase0-baseline/probe.py` — disposable diagnostic driver (`core`, `ui`, `llm`, `lifecycle`, `server`). It uses synthetic content and local isolated stores; `core` reuploads data, so rerunning it changes its diagnostic counts.
- `probe-core.txt`, `probe-ui.txt`, `probe-llm.txt`, `probe-lifecycle.txt`, `probe-server.txt` in that directory — observations summarized above.

A clean clone needs a fresh venv and model caches; the supplied minimum-version requirements alone have not been proven sufficient. No full real-model upload-to-audit-to-review-to-re-audit scenario was executed. No accuracy, F1, evidence-support or audit-throughput claim is justified by Phase 0.

## Recommended next step

Approve Phase 1 only after reviewing [the roadmap](IMPLEMENTATION_ROADMAP.md). Start with document/version identities, immutable originals, honest extraction outcomes and source-backed retrieval. Preserve the existing graph/UI while adding this foundation. B01–B05 must be resolved before presenting subsequent audit output as verified; their graph/review changes are explicitly scheduled in Phase 2. See [architecture](ARCHITECTURE.md) and [contribution boundaries](EXISTING_VS_NEW_FEATURES.md).
