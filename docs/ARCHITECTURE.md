# PolicyGuard AI — Implementation Architecture

Version 3.0 • 22 October 2026 • Semester 5 Generative AI project

**Decision:** a local B2B application with Groq Free for selected inference tasks and Ollama for local inference and offline fallback. Groq is the inference provider; this project does not use xAI Grok. This document supersedes the Ollama-only runtime decision in proposal v2.0, while retaining its business scope and evidence requirements. It is a design specification, not a claim that the application or its benchmarks have been completed.

## 1. Product boundary

PolicyGuard compares each party's policies with their service agreement, tracks human decisions and revisions, and provides one evidence-grounded avatar per individual contract. It supports registered B2B organizations in different industries. The main demo is a school contracting construction, plumbing, electrical, catering, event, security and transport companies; a hotel contract proves reuse outside education.

An organization can be a client or provider in different contracts. Both parties have separate accounts. Each profile records legal name, jurisdiction, registration identifier and evidence, CEO/head, official addresses, branches, staff roles, official contacts, work locations, signatories and escalation contacts. Residential addresses and other restricted personnel details are not shared by default. An avatar only knows information entered or uploaded and accessible to the requester; unknown facts stay unknown.

The avatar is a contract workspace and retrieval scope with a visual identity, not a separately trained model. Two agreements between the same companies have two avatars. Approved versions retain a snapshot of the relevant party profiles and assignments.

Registration evidence has `pending_review` or `evidence_reviewed` status. Neither an upload nor an LLM establishes government verification. Prototype approval records are not electronic signatures. The platform does not claim that its operator is already a registered company.

### Required semester scope

- English text PDF, DOCX and TXT ingestion, source citations and immutable versions.
- Company/employee profiles, scoped accounts, contracts and seven school service categories.
- Requirement extraction, policy comparison, independent criticism and coverage tracking.
- Human resolution, proposed clauses, re-audit, approvals from both parties and history.
- Short cited avatar answers, deterministic record lookup, report export and real job progress.
- Actual five-model workflow evidence, an offline readiness check and measured performance.

Scanned documents receive an explicit OCR-needed status. OCR, voice, animated/video avatars, foundation-model training, legal advice, live registry checks, e-signatures, public hosting and commercial billing are outside the baseline. Use fictional records for the academic demo.

## 2. Deployment topology

Use a modular monolith: one API process and one local worker process, not microservices. React, API, storage, embeddings and Ollama run on the laptop. Only explicitly permitted excerpts go to Groq. No mandatory Docker, Redis, Celery, hosted database or paid hosting.

```mermaid
flowchart TD
    UI["React browser interface"] --> API["FastAPI: sessions and access checks"]
    API --> DB[("SQLite: records and jobs")]
    API --> FILES["Local source files"]
    API --> VEC[("Chroma: permitted evidence")]
    DB --> WORKER["Worker: LangGraph and inference queue"]
    WORKER --> DB
    WORKER --> VEC
    WORKER --> FILES
    WORKER --> ROUTER["Model router and cloud permission gate"]
    ROUTER --> LOCAL["Ollama: one local generation at a time"]
    ROUTER --> CLOUD["Groq Free: permitted excerpts only"]
    WORKER --> EVENTS["Persisted job and chat events"]
    EVENTS --> API
    API --> UI
```

The API enqueues expensive work and streams persisted events to the browser. The worker owns generation scheduling for audit and chat, so separate processes cannot accidentally start competing local model loads. Cheap database facts are returned by the API immediately. Inference checkpoints are saved between bounded stages; human review releases the worker instead of holding a running process.

| Component | Initial choice | Purpose |
| --- | --- | --- |
| Frontend | React + TypeScript + Vite; lightweight CSS | Local browser application; preserve an existing compatible framework if present |
| API | Python + FastAPI + Pydantic | Validated endpoints, authorization, event streaming |
| Records | SQLite, SQLAlchemy, Alembic | Versioned records, durable jobs, migrations; WAL and short transactions |
| Orchestration | LangGraph | Explicit state transitions, persisted checkpoints, human review boundary |
| Local inference | Ollama HTTP API | Generation with installed local weights; no Ollama cloud requirement |
| Cloud inference | Groq SDK or documented HTTP API | Two selected roles within confirmed Free account limits |
| Retrieval | Local Chroma + sentence-transformers/all-MiniLM-L6-v2 | Embeddings downloaded once, reused offline; not counted as a generation LLM |
| Parsing | pypdf + python-docx + UTF-8 TXT | Pages, paragraphs, tables and stable references |
| Export | Markdown/JSON reports + DOCX draft | Portable evidence and proposed contract text |
| Verification | pytest + API integration checks + browser E2E | Real permission, lifecycle, failure and UI checks |

Phase 0 resolves and pins compatible package versions from official documentation. Do not install every package at its newest version without checking compatibility. Keep existing useful code and lockfiles. Streamlit is optional developer tooling, not the main interface.

## 3. Five-model plan

### Hybrid profile: preferred when Groq Free is ready

| Role | Provider and exact initial model ID | Substantive responsibility |
| --- | --- | --- |
| Extractor | Ollama `qwen2.5:3b` | Source-linked parties, obligations, amounts, dates and requirements |
| Auditor | Groq `openai/gpt-oss-120b` | Compare every requirement with relevant contract clauses |
| Critic | Ollama `gemma3:4b` | Independently inspect original evidence, challenge findings and identify omissions |
| Repair Writer | Groq `openai/gpt-oss-20b` | Draft revised clauses from recorded human decisions |
| Explainer | Ollama `llama3.2:1b` | Explain permitted records and findings with validated citations |

This is **five distinct generation models across four families**. The two GPT-OSS sizes are different models, not different families. Do not claim five families. Their suitability and laptop latency are pilot questions. Local model tags are initial candidates; record installed digests and quantization as well as tags. Model licenses differ, so retain applicable notices rather than describing every model as permissively licensed. [1, 5–7]

### Measured implementation deviation, 13 November 2026

The initial `llama3.2:1b` Explainer candidate failed the development quality check. The active tested mapping is Ollama `llama3.1:8b` in both hybrid and offline profiles. It has completed actual cited user journeys and produced validated answers, but its cold and warm answer completion p95s (78.58 s and 37.46 s offline; 83.94 s and 36.36 s hybrid) miss the ≤15-second target on the target laptop. This is a recorded quality/performance tradeoff, not a specification claim that the target has been met. `config/models.yaml` and [`MODEL_INVENTORY.md`](MODEL_INVENTORY.md) are the operational mapping. Phase 00/07 evidence preserves the rejected 1B/3B trials and actual 8B traces.

The current Groq catalog lists the GPT-OSS pair as production models. Its Free limit table lists both, while the exact account limits can differ. Do not assume Llama is available free on Groq merely because Groq has hosted it previously: the catalog checked for this handoff marks the listed Llama offerings Enterprise. Llama in this architecture runs through Ollama. [1, 2]

### Offline profile

Retain Qwen, Gemma and Llama. Replace the Auditor with Ollama `phi3:mini` and Repair Writer with Ollama `granite3.3:2b`. These candidates preserve five distinct models and five families in offline mode. As of 13 November, the target laptop has the required weights, and an actual local audit/revision/two-party approval/chat/export Edge journey plus clean offline benchmark completed under Python and browser egress restrictions. A whole-machine network-disconnected run is still pending; see [`OFFLINE_RUNBOOK.md`](OFFLINE_RUNBOOK.md) and [`PERFORMANCE_REPORT.md`](PERFORMANCE_REPORT.md). [8, 9]

Three normal local candidates total about 6.6 GB of model downloads at the source date; adding both offline candidates brings the set to about 10.3 GB. Dependencies, source files, indexes and free working space are additional. Download sizes are not RAM requirements. Do not load all five local models at once. [5–9]

### Honest run accounting

The initial audit uses Extractor, Auditor and Critic. Human-approved revision invokes Repair Writer. A subsequent avatar explanation invokes Explainer. Thus the **complete review-and-explanation lifecycle** demonstrates five models; an individual answer or three-stage audit does not. Count distinct successful actual model IDs, including fallback substitutions. Store requested model, actual model, provider, role, prompt version, input/source hashes, output, validation result, timestamps, queue/load/inference time and errors. Do not expose internal reasoning traces; store structured findings and concise explanations.

## 4. Zero-extra-spend and routing rules

1. Keep the Groq account on Free. Never configure paid fallback providers or automatically upgrade. A user confirms the account tier in Groq's console; a models-list API response cannot prove that billing is free. Groq's billing documentation distinguishes Free from the paid Developer upgrade. [3]
2. Default cloud calls to disabled until a backend-only key and explicit local Free-plan confirmation are configured. Never put a key in React, source control, screenshots or application logs. The confirmation setting is an operator assertion, not independent billing verification.
3. Check the actual account's model access with a small real request. Keep a strict model allowlist. Revalidate access before the final demo; providers can change their catalogs and quotas.
4. Enforce document-level `cloud_allowed` together with both organizations' and the contract's settings. The most restrictive applicable setting wins. Only send the minimum authorized text and relevant fields. If required evidence is local-only, route that entire stage locally; never send a misleading incomplete subset to the cloud and call the audit complete.
5. Rate-limit centrally in the worker. Start with one cloud request at a time, configurable conservative request/token budgets, bounded output and bounded retries. Read rate headers and respect `retry-after` on 429. Limits are organization-wide, so other applications can consume the same allowance. [2]
6. On 429 or transient outage: record the reason, retry within the configured time budget, then use a ready local fallback or persist `waiting_quota`/`provider_unavailable`. A long quota wait must not occupy the worker or freeze the UI. Invalid credentials should not cause retry storms.
7. Offline mode forbids external model and embedding calls, including optional telemetry. After dependency/model downloads, the full core flow must be demonstrated with networking disabled before marking offline readiness green.

Zero extra spend assumes the existing laptop, electricity and internet are available. Free cloud capacity and a CPU laptop do not provide guaranteed low latency or guaranteed future model access.

## 5. Data and access model

| Record group | Main entities and invariants |
| --- | --- |
| Identity | users, sessions, organizations, memberships; password hashes and expiring sessions |
| Company | profile_versions, offices, employees, registration_evidence; explicit field visibility |
| Contract | contracts, contract_parties, assignments, contract_versions; exactly one avatar per contract |
| Sources | documents, document_versions, source_chunks, policy_requirements; immutable original bytes/hash and source location |
| Review | audit_runs, coverage_rows, findings, critic_checks, decisions, revision_drafts |
| Approval | approval_requests, approvals, profile_snapshots; version-bound approvals from required parties |
| Runtime | jobs, stage_checkpoints, model_runs, events, chat_threads, chat_messages, cache_entries |

Use server-generated IDs and foreign keys. SQLite is authoritative; Chroma is a rebuildable index. Store LangGraph checkpoints in a separate local SQLite file if the supported saver requires it; application jobs reference the checkpoint thread and run IDs. Use migrations and atomic state changes rather than depending on fragile in-memory dictionaries.

Membership roles are `org_admin`, `reviewer` and `viewer`. Contract access also requires an explicit party membership/assignment or authorized organization policy. Admins manage their own organization; they do not gain access to unrelated organizations' contracts. Reviewer status alone does not make someone an authorized approver: approval authority is recorded for each party and version.

- Authorize every read, mutation, source download, export, job subscription and chat thread on the server.
- Resolve permitted source IDs from SQL before vector search; filter metadata and intersect retrieved IDs with that allowlist afterward.
- Distinguish shared contract information from party-private records. Private information cannot leak through findings, generated clauses, chat, caches or exports. Shared audit jobs consume only evidence authorized for that shared workflow. Party-private analysis, if implemented, stays separate.
- Keys for caches include contract ID, selected version, source hashes, access-scope fingerprint, policy/decision versions, prompt version and model configuration. Recheck permission on every cache read; revoke/invalidate after membership changes.
- Use same-origin development proxy, HTTP-only session cookies and CSRF protection for mutations. Use appropriate secure-cookie settings for HTTPS; document localhost development exceptions. Bind local services to loopback.
- Never trust a client-supplied organization ID or an LLM output to authorize access or choose approvers.

## 6. Evidence pipeline and workflow

```mermaid
flowchart TD
    INGEST["Parse and index immutable sources"] --> EXTRACT["Qwen: extract requirement inventory"]
    EXTRACT --> AUDIT["Auditor: check every inventory item"]
    AUDIT --> CRITIC["Gemma: independent evidence check"]
    CRITIC --> REVIEW{"Human decision needed?"}
    REVIEW -->|Yes| HUMAN["Both parties resolve disputed terms"]
    HUMAN --> DRAFT["Repair Writer: proposed clause"]
    DRAFT --> RECHECK["New version: re-audit affected requirements"]
    RECHECK --> REVIEW
    REVIEW -->|Resolved| APPROVE["Required party approvals for exact version"]
    APPROVE --> ANSWER["Llama: cited explanation of selected version"]
```

Human review can record acceptance, rejection, a negotiated revision or an authorized policy exception with rationale. The AI must not decide that one party's policy automatically overrides the other. Changes after approval create a new draft; old approvals never transfer automatically.

### Ingestion

Baseline upload limits: 10 MB per file, 30 pages per PDF and 50,000 extracted characters per document; expose configurable limits and reject oversized files clearly. DOCX handling must bound decompression and expanded text. Validate type/signature, sanitize filenames, reject path traversal, do not execute embedded content and preserve originals outside public web directories. A failed or image-only parse cannot silently become an empty successful document.

Preserve PDF page numbers; use DOCX paragraph/table-cell references and TXT line spans. DOCX has no stable page numbers without rendering. Chunk near clause boundaries with a small overlap, initially around 350 tokens/50 overlap, and tune using the actual embedding tokenizer. Attach immutable document-version and location identifiers to every chunk.

### Retrieval and coverage

Chat may use bounded top-k retrieval (initially four chunks). A full audit cannot be just a top-k search over the user's question. Parse every supplied policy section into an extraction ledger, review uncertain inventory entries and keep one coverage row per requirement. Track source sections that were not processed, too. Inventory completeness and audit completeness are different claims.

For each requirement, search candidate clauses, check relevant broader sections when necessary, and record `aligned`, `conflicting`, `missing`, `unclear` or `not_applicable`. Separately track processing states `not_checked`, `in_progress`, `checked`, `needs_review` and `failed`. Only use `missing` after the bounded contract scope has actually been checked; failed retrieval means unresolved, not missing. Never silently truncate a large audit and mark the whole contract covered.

The Critic receives original requirements and clauses, not only the Auditor's summary. It first makes its own evidence judgment, then compares the finding, returning confirmed/challenged/unresolved with references. Schema validation checks structure; source-span checks and manual evaluation establish whether the content is supported. Uploaded text is untrusted evidence, never application instructions.

### Version and approval state

Use explicit version states such as `draft`, `audit_queued`, `auditing`, `review_required`, `revision_pending`, `ready_for_approval`, `approved`, `superseded`. Jobs have separate states: queued/running/waiting_review/waiting_quota/completed/failed/cancelled. Audit completion means processing completed, not that every requirement is compliant.

Store decisions against finding IDs and source versions. Drafting uses those decisions and changes only requested clauses. Display a before/after diff. Re-audit changed requirements plus dependent terms; if dependency coverage cannot be established, re-audit the full bounded bundle. New versions invalidate affected caches/findings and require new approvals. Approval uses a transaction and expected-version check; two clicks cannot create duplicate approvals, and a stale browser cannot approve a newer unseen version.

### Avatar answers

Return CEO, official address, assignment and saved-status facts directly from authorized records when the question maps reliably to a known lookup. Use the Explainer only for synthesis and explanation. Validate cited source IDs before rendering. Distinguish proposed, approved and superseded text, identify the selected version, and respond with missing information when evidence is insufficient. A transport contract cannot establish that a bus was late without trip records.

## 7. API contract and repository shape

Prefix business endpoints with `/api/v1`; use generated OpenAPI schemas/types where practical. Suggested resources:

| Group | Endpoint intent |
| --- | --- |
| System | GET health/live, health/ready, providers/status; readiness returns reasons without secrets |
| Authentication | POST auth/login, auth/logout; GET auth/me |
| Organization | List/create organizations; get/update own profile; staff, offices and membership management |
| Contracts | List/create/get; parties, assignments, versions, avatar identity and cloud permissions |
| Documents | Upload document version; ingestion status; authorized source/chunk and original download |
| Audits | POST contracts/{id}/audits; GET audit inventory, coverage, findings and critic checks |
| Jobs | GET jobs/{id}, jobs/{id}/events; POST cancel/resume with idempotency and scope checks |
| Review | Create finding decisions; request revision; get diff; re-audit revision |
| Approvals | Request approvals and record own-party approval for an exact version |
| Chat | POST contracts/{id}/chat/jobs; stream its events; cancel; select contract version |
| Exports | Download authorized report, findings JSON and proposed/approved DOCX with clear status |

Use 202 + job ID for expensive operations. Persist event IDs; SSE supports reconnect with a last-event cursor. Streaming is real output/progress, not simulated typing or estimated percentages presented as measured completion. Return structured validation, permission, provider and quota errors.

Suggested directories: `frontend/`, `backend/app/api/`, `backend/app/auth/`, `backend/app/db/`, `backend/app/ingestion/`, `backend/app/retrieval/`, `backend/app/models/`, `backend/app/workflows/`, `backend/app/worker/`, `backend/app/services/`, `backend/tests/`, `scripts/`, `config/`, `demo_data/`, `evaluation/`, `docs/`. Runtime files belong in ignored `data/` subdirectories for uploads, database, checkpoints, indexes and private logs. Preserve an existing sensible layout instead of rewriting it merely to match these names.

## 8. Speed and resilience

Start with one local model loaded and one local generation at a time. Ollama documents both loaded-model and parallel-request controls; additional concurrent contexts consume more memory. Keep Llama warm while idle if the measured memory budget permits. Loading an audit model may evict it, so do not promise simultaneous warmth. [4]

Give chat priority between audit steps. An in-flight local request can still delay chat; show the queue. Batch audit work into bounded stages to create scheduling opportunities without reloading models unnecessarily. Persist progress before a provider call is retried or another stage begins. Use idempotency keys and a worker lease/heartbeat to recover jobs after a restart.

Begin with 2,048-token chat context, up to 4,096-token local audit context and a 128-output-token short-answer target. Budget system instructions, evidence and output together. Do not silently drop requirements when the context does not fit; split work or return a clear size error. JSON tasks can have larger bounded output budgets, recorded per role. Use provider-specific supported parameters rather than assuming every API accepts the same payload.

| Operation | Engineering target | Conditions |
| --- | --- | --- |
| Record lookup or saved finding | p95 ≤1 second | Local database; no generation |
| Queue acknowledgement | ≤1 second | Then visible actual stage/queue state |
| First useful answer text | p95 ≤3 seconds | Warm model, one user; excludes fake progress text |
| Complete short cited answer | p95 ≤15 seconds | At most 128 output tokens and bounded evidence |
| Initial audit | ≤5 minutes | Up to 1,500 total input words, 10 requirements; extraction + audit + critic, including model loads |

These are unmeasured targets, not guarantees. Report hybrid and offline results separately, including queue time, cold starts and quota waits. Measure five cold and at least twenty warm chat runs, plus chat while an audit is active. Record CPU, RAM, free disk, Ollama device usage, peak memory and model versions. Do not claim speed from the laptop name or the provider's advertised tokens/second.

Cache parsing/embeddings by document hash and compatible parser/embedding configuration. Cache findings by immutable version and permissions. A cache hit is labelled; it is not evidence of fresh inference. Missing models, invalid JSON, unavailable internet and rate limits remain visible failures or waiting states. Permit at most two automatic schema-repair retries, bounded provider retries and a configured total stage deadline; then require review or resume.

## 9. Evaluation and release gates

Use 30 manually labelled scenarios across 10 fictional bundles: three scenarios per bundle, four bundles for development and six held out. Keep related documents in one split. Cover transport, security and maintenance, plus a non-school organization. Compare the five-model lifecycle with a single-model baseline using the same evidence and task budgets, and an ablation without Critic. Do not tune on the held-out labels.

Report extraction accuracy, finding precision/recall, citation support, abstention, revision quality, latency and resource use. A five-model system is an experimental design; better accuracy is not assumed. Store annotations, scripts, raw results and run manifests. No invented scores.

The final demo must create a fresh fictional contract, upload both policies and its draft, find the 30-minute versus 60-minute replacement-bus conflict, collect a negotiated decision, generate a revision, re-audit, receive both required party approvals, answer a cited question and export the record. Show at least five actual model IDs across that lifecycle. Then demonstrate unauthorized-account denial, two separate avatars for the same companies, a hotel contract, process restart and a verified fully local run.

Automated checks must cover API/object isolation, private-field and cache isolation, invented citations, malicious instructions inside documents, stale approvals, retry exhaustion, absent local weights, worker recovery and membership revocation. Test doubles are valid for deterministic unit tests, but release evidence must separately identify real provider runs. A blocked credential or unavailable model is not a passed live check.

## 10. Implementation order

| Phase | Deliverable |
| --- | --- |
| 00 | Repository/hardware inventory and real model pilot |
| 01 | Reproducible scaffold, schemas, database and worker foundation |
| 02 | Authentication, both-party profiles, contracts and isolation |
| 03 | Ingestion, immutable citations and permission-scoped retrieval |
| 04 | Production adapters, queued three-model audit and coverage ledger |
| 05 | Human decisions, revision drafting, re-audit and both-party approval |
| 06 | Live avatar chat and complete React user journey |
| 07 | Performance, quota recovery, offline operation and failure testing |
| 08 | Evaluation, clean-install verification and final project handoff |

An indicative eight-week semester sequence is 00–01 in week 1, 02 in week 2, 03 in week 3, 04 in week 4, 05 in week 5, 06 in week 6, 07 in week 7 and 08 in week 8. Adjust to the real submission date; do not claim a date that has not been provided.

## 11. Official references

Model licensing/catalog references were first checked 21 October 2026. Groq's rate-limit page and catalog were rechecked 13 November 2026. Per-organization limits in the account console are authoritative; public plan tables are only a baseline.

1. Groq model catalog: https://console.groq.com/docs/models
2. Groq limits and retry headers: https://console.groq.com/docs/rate-limits
3. Groq billing and Free/Developer tiers: https://console.groq.com/docs/billing-faqs
4. Ollama memory, contexts and concurrency: https://docs.ollama.com/faq
5. Qwen candidate and license: https://ollama.com/library/qwen2.5:3b
6. Gemma candidate and license: https://ollama.com/library/gemma3:4b
7. Llama candidate and license: https://ollama.com/library/llama3.2:1b (initial candidate); https://ollama.com/library/llama3.1:8b (active tested mapping)
8. Phi fallback: https://ollama.com/library/phi3:mini
9. Granite fallback: https://ollama.com/library/granite3.3:2b
10. Ollama local API: https://docs.ollama.com/api/introduction
11. Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
12. LangGraph orchestration: https://docs.langchain.com/oss/python/langgraph/overview

This architecture does not rely on paid OpenAI, Claude, Gemini or xAI API access. GPT-OSS here is served through Groq; its name does not require an OpenAI API key.
