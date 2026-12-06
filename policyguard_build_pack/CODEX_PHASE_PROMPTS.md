# PolicyGuard AI — Copy-and-Paste Codex Prompts

Prepared 22 October 2026. Read ARCHITECTURE.md first. Put this build pack in your project, paste the master prompt once, then Phase 00 through Phase 08 one at a time. Wait for each phase to finish. Read START_HERE.md for setup details.

## Master prompt

```text
You are implementing PolicyGuard AI, a fifth-semester Generative AI project. Build the real application incrementally in this repository, following the supplied ARCHITECTURE.md (version 3). Read that file completely before implementation. Locate it in policyguard_build_pack/ or the current repository; if it is not present, ask me to supply it rather than inventing its contents.

FIRST TURN WITH THIS PROMPT
Inspect the repository, git status, applicable AGENTS.md instructions, existing stack and lockfiles. Preserve unrelated work. Copy the supplied architecture to docs/ARCHITECTURE.md if appropriate, without overwriting a newer version. Create docs/PROJECT_STATE.md, docs/DECISIONS.md and docs/ACCEPTANCE.md. Record the scope, phase sequence and current unverified conditions. Do not start application implementation until I paste Phase 00. Do not modify AGENTS.md to bypass existing rules.

PRODUCT CONTRACT
This is a general B2B contract/policy application; a school is the primary demo, and a hotel is a second industry. School service categories: construction, plumbing, electrical, catering, events, security and student/teacher transport. Maintain both organizations' legal identity, registration evidence, CEO/head, official addresses, branches, employees, roles, official contacts, assignments, authorized signatories and escalation contacts. Use one avatar per individual contract, with a shared model engine and permission-scoped retrieval. Two contracts between the same companies must remain separate. The avatar knows entered evidence, not invented facts. Private employee details are restricted.

Support text PDF/DOCX/TXT, versioned policies/contracts, requirement extraction, complete coverage tracking, audit findings, independent criticism, human decisions, proposed clauses, re-audit, approvals by authorized representatives of both parties, cited avatar answers, history and exports. Preserve originals. An approved contract retains party-profile snapshots. Registration evidence is not automatic government verification. Recorded approval is not an electronic signature. Use fictional demo records.

TECHNICAL CONTRACT
Use React + TypeScript (Vite for a new repo), Python FastAPI, LangGraph, SQLite/SQLAlchemy/Alembic, local Chroma, local sentence embeddings, Ollama and Groq Free. Preserve a compatible existing frontend framework. Use one local worker, persistent job state and event streaming. No mandatory Docker, Redis, paid database, cloud deployment, Lovable credit purchase or GPU rental. Follow docs/ARCHITECTURE.md for permissions, states, source references, endpoints and performance targets. Frontend and API run locally on the demo laptop.

MODEL CONTRACT
Initial hybrid mapping:
- Extractor: Ollama qwen2.5:3b.
- Auditor: Groq openai/gpt-oss-120b.
- Critic: Ollama gemma3:4b.
- Repair Writer: Groq openai/gpt-oss-20b.
- Explainer: Ollama llama3.2:1b.
Offline mapping substitutes phi3:mini for Auditor and granite3.3:2b for Repair Writer, both through Ollama. Other roles stay unchanged. Pilot candidates and record exact installed digests. Five roles are not automatically five models. Hybrid has five distinct generation models across four families. A complete audit/revision/explanation lifecycle demonstrates all five; normal chat uses one model, and factual lookups can use zero. Embeddings do not count. Every trace records requested and actual model, role, provider, source versions, validation result and timing. Never silently change models or report a fallback duplicate as an additional model.

COST, CLOUD AND HARDWARE CONTRACT
The user has a Lenovo ThinkPad T480s and Ollama; RAM, CPU and acceleration are unknown. Do not infer laptop hardware from a cloud development container. Detect your execution environment. If it is not the laptop, create a PowerShell-compatible diagnostic/pilot script and clearly separate development-host results from target-laptop results. Remote localhost is not the user's laptop. No benchmark is passed without an actual measurement on the specified machine.
There must be no required paid service. Groq is distinct from xAI Grok; use Groq only. Keep cloud calls disabled until a backend-only GROQ_API_KEY and a local operator confirmation of the Free account are configured. A flag or models-list response cannot verify billing status independently. Never request a secret in chat. Supply .env.example and local setup instructions; ignore .env in git. No paid fallback, auto-upgrade or account changes. Respect quotas and document cloud availability changes. Before any cloud request enforce the applicable organization, contract and document cloud permissions. Local-only evidence routes the entire affected stage locally.

PERFORMANCE AND QUALITY CONTRACT
Return saved records directly, parse/embed each source version once, stream short chat answers and queue audits. Begin with one local generation at a time; chat priority applies between audit steps, not magical preemption of an in-flight call. Keep context and output bounded. Do not silently omit requirements to make an audit faster. Full audit needs a requirement and source-section coverage ledger; top-k retrieval alone is insufficient. Cache keys and reads enforce source versions and access scope. All model outputs are schema-validated; citations must exist and be authorized. Missing evidence produces an explicit unresolved/unknown response. Model outputs cannot authorize access, approve a version or execute commands.

WORKING RULES FOR EVERY PHASE
1. Read docs/PROJECT_STATE.md, docs/DECISIONS.md, docs/ARCHITECTURE.md and the applicable instructions before editing. Inspect actual code rather than assuming a previous phase succeeded.
2. Implement only the requested phase and repair its necessary prerequisites. Make routine implementation choices independently and record them. Do not ask me to approve ordinary reversible code edits. Do not deploy, push, purchase or send messages.
3. Use current official documentation where needed; select compatible pinned dependencies. Keep Windows PowerShell and local startup usable. Do not reset the repo, discard my changes or rewrite the application unnecessarily.
4. Implement real integrations. Test doubles are allowed in clearly marked automated tests; never use them as live demo output. Missing credentials, unavailable models and unavailable browser tools must be reported as blocked checks, not passes. Continue useful independent work while such checks are blocked.
5. Run focused checks that establish this phase's behavior. Fix failures you introduce. Keep actual command results and concise evidence. Do not invent tests, metrics, model responses or completed features.
6. Update PROJECT_STATE with phase status: not_started, in_progress, implemented_unverified, blocked or verified. Record changed files, commands/results, live versus mocked checks, unresolved risks and the exact next action. Keep a requirements-to-implementation/check mapping in ACCEPTANCE.
7. End with a concise explanation, reproducible startup/test commands, a short manual check and any blocker. Stop after this phase; wait for my next phase prompt. Do not abandon unfinished work merely because the feature looks visually complete.

FINAL ACCEPTANCE
A fresh contract must complete upload, extraction, audit, criticism, human resolution, generated revision, re-audit, both-party approval, cited avatar chat and export. Demonstrate five actual model IDs across the lifecycle, organization/contract/private-field isolation, restart recovery, a non-school contract and offline operation after installing fallback weights. Report measured laptop performance and missed targets. The app is not complete while these release checks are unverified.
```

## Phase 00

```text
Implement Phase 00 of PolicyGuard AI: repository inventory and feasibility pilot. Follow CODEX_MASTER_PROMPT and docs/ARCHITECTURE.md. Read current project state first.

Tasks:
1. Inventory repository structure, existing features, dependency versions, Python/Node/Ollama availability and installed model tags. Identify whether you are running on my actual Lenovo T480s or a remote development host. Never label a remote machine's CPU/RAM as my laptop.
2. Create scripts/doctor.py plus a PowerShell-friendly wrapper or documented command. Report OS, CPU, installed/available RAM, free disk, Ollama reachability/version, installed model digests and available acceleration from actual runtime information. Do not collect secrets. Report unavailable facts explicitly.
3. Create config/models.yaml with the exact hybrid and offline mappings in the architecture, per-role context/output budgets, provider/model allowlists and clearly unverified readiness fields. Create .env.example with cloud disabled by default, local endpoints, server-only key placeholder and documented Free-plan operator confirmation. Never expose the key.
4. Implement a small reusable pilot that calls one role/model at a time with a fictional 30-versus-60-minute replacement-bus example. Check valid structured output, source IDs and a short explanation. List available Groq models and make minimal real requests only when locally configured and permitted; a catalog listing alone is not a successful inference test.
5. Inventory storage before downloading missing weights. Use explicit model pulls, one at a time; do not delete existing weights. Explain the download and memory distinction. If running remotely, supply the laptop commands rather than pretending a remote download installed models on my laptop.
6. Record one cold and three warm pilot runs per tested candidate, output quality issues, model load/inference time and any failed or blocked calls. This is preliminary feasibility, not the final percentile benchmark. Preserve licenses/notices and official source links.

Deliver docs/PILOT_REPORT.md, diagnostic/pilot scripts, model configuration and setup instructions. Mark target-laptop verification pending if you cannot access the laptop. If a candidate is unavailable or too slow, record a reasoned replacement proposal; do not silently change the five-model requirement or require payment.

Acceptance: diagnostics run without revealing secrets; actual provider calls are distinguishable from blocked checks; model counts reflect successful real calls; a missing Groq key leaves local work usable. State what has and has not been established about speed. Update project state and stop after Phase 00.
```

## Phase 01

```text
Implement Phase 01 of PolicyGuard AI: reproducible application foundation. Follow the master prompt, architecture and current project state. Preserve Phase 00 pilot evidence.

Tasks:
1. Create or adapt the React/TypeScript frontend and Python FastAPI backend. Use one API process and one worker process. Pin compatible dependencies and include lockfiles. Provide separate Windows PowerShell startup commands and a reliable optional launcher; do not require Docker.
2. Create Pydantic request/response schemas, SQLAlchemy models and Alembic migrations for the architecture's identity, company, contract, version, source, review, approval, job, event and model-run record groups. Add foreign keys and uniqueness constraints. Use SQLite WAL, short transactions and explicit migrations. Design records for later phases without implementing every feature now.
3. Implement liveness/readiness endpoints and config validation. Readiness must report missing providers as degraded/blocked without stopping basic record access. Keep data paths configurable and local; ignore database files, private logs, uploads, downloaded weights and secrets in git.
4. Build a durable queue foundation with transactional job claiming, lease/heartbeat, cancellation flag, retry metadata, idempotency key and persisted event IDs. The worker handles expensive operations. Implement event streaming/reconnection to the browser with correct cleanup.
5. Add a basic frontend shell, API client, typed errors and a system-status page. Status comes from the backend; no hardcoded green provider badges or invented audit completion. Configure a same-origin development proxy.
6. Create idempotent fictional seed infrastructure and a concise README for installation, migration, development startup and shutdown. Seed credentials must be local development-only and documented as such.

Acceptance: a fresh empty data directory migrates and starts; repeated migrations are safe; the frontend shows actual backend health; a small non-LLM worker job survives process restart and does not execute twice after a duplicate submission. Verify production frontend build and backend smoke checks. Do not treat a placeholder model adapter as live inference. Update state and stop after Phase 01.
```

## Phase 02

```text
Implement Phase 02 of PolicyGuard AI: accounts, both-party company profiles and contract isolation. Read the master prompt, architecture, decisions and actual Phase 01 implementation.

Tasks:
1. Implement login/logout/current-session with properly hashed passwords, expiring HTTP-only cookie sessions and CSRF protection. Scope local CORS/origins and document localhost cookie settings. No unauthenticated business-data endpoints.
2. Add organizations, memberships and org_admin/reviewer/viewer roles. Add legal name, industry, jurisdiction, registration ID/evidence status, CEO/head, official addresses/branches, employees, official contacts and roles. Keep restricted personnel fields private by default. No auto-government-verification claim.
3. Add contracts, parties, category, project site, assignments, authorized approvers and escalation contacts. Generate one stable lightweight visual avatar per contract. Support multiple contracts between the same parties; never scope data by category alone.
4. Implement profile versions and the structure for approved-version snapshots. Implement shared versus party-private fields and cloud permissions at organization, contract and document-policy levels; the most restrictive applicable setting wins.
5. Add usable profile, employee, contract-list and create-contract screens connected to real endpoints. Create fictional school and provider records for all seven service categories, plus a hotel example. Include two party accounts and a third unrelated account.
6. Centralize backend authorization for object access, mutations and field serialization. Do not rely on hiding buttons. Restrict approver assignment to authorized users for their own organization.

Acceptance: each party sees its permitted shared contract fields, but not the other's private personnel data; unrelated accounts cannot enumerate, fetch or mutate contract objects by changing IDs. Test membership revocation and viewer mutation denial. Verify two contracts between the same parties remain separate. Test direct API access as well as UI behavior. Update project state and stop after Phase 02.
```

## Phase 03

```text
Implement Phase 03 of PolicyGuard AI: source ingestion, citations and local retrieval. Follow the established architecture and authorization layer.

Tasks:
1. Implement authorized upload of text PDF, DOCX and TXT as immutable document versions. Enforce configured size/page/text limits, validate types, prevent path traversal and bound DOCX decompression. Preserve original bytes and content hashes outside public directories. Uploading changed content creates a new version.
2. Parse PDF pages, DOCX paragraphs/table cells and TXT line spans. Detect empty/image-only PDF input and return OCR-needed rather than successful empty content. Keep unsupported/corrupt input failures visible.
3. Create deterministic source references containing document-version ID and page/paragraph/line position. Chunk around clauses, with bounded overlap and tokenizer-aware limits. Preserve ordering and source-section extraction coverage.
4. Download/use local sentence-transformers/all-MiniLM-L6-v2 embeddings and persist a local Chroma index. SQLite remains authoritative. Cache by content, parser and embedding configuration. Make index rebuilding idempotent and recoverable after interrupted ingestion.
5. Implement permission-scoped retrieval: determine permitted source IDs in SQL, apply metadata filters, then intersect results with the allowlist. Never search all tenants and trust an LLM to hide restricted results. Bind sources to contract and version. Check permission again on source display and original download.
6. Add document list, upload progress, parse/index states and a citation viewer in React. Clearly show filename, selected version and source location. A source link must resolve to stored evidence, not a fabricated URL.

Acceptance: PDF, DOCX tables and TXT fixtures have correct source locations; scanned/corrupt/oversized fixtures fail clearly; re-upload/reindex is idempotent; changing a version cannot reuse stale source references. Verify cross-contract and private-document denial through retrieval and downloads. Confirm embeddings operate without a hosted API after initial download. Update state and stop after Phase 03.
```

## Phase 04

```text
Implement Phase 04 of PolicyGuard AI: real model adapters and the queued Extractor–Auditor–Critic audit. Reuse the Phase 00 pilot code where sound. Follow all cost, source and permission rules in the architecture.

Tasks:
1. Create typed Ollama and Groq adapters with model capability checks, schema validation, bounded timeouts/output, streaming where supported and normalized usage/timing/error records. Use documented provider-specific parameters. Keep model configuration separate from workflow logic. Allow at most two schema-repair attempts and bounded provider retries; malformed output never becomes a successful finding.
2. Implement the centralized router: readiness, cloud eligibility, strict Groq model allowlist, quota scheduling, Retry-After handling, ready local fallback and explicit waiting states. If any evidence required by a stage is local-only, run that stage locally. Never send private evidence through a shared workflow. Record requested versus actual models for every call.
3. Implement a persisted LangGraph workflow with ingestion-ready validation, source-section extraction, requirement inventory, batched requirement audit, independent Critic check and review-required completion. Integrate the existing worker queue and event stream. Persist checkpoints and resume from a safe stage boundary after restart.
4. Track both source-section processing and one coverage row per extracted requirement. Distinguish not-checked, failed and needs-review processing from aligned/conflicting/missing/unclear/not-applicable findings. Broaden clause search before claiming a clause is missing. Unprocessed inventory must prevent a false full-coverage label.
5. Make the Critic judge original evidence before comparing the Auditor's conclusion. Preserve confirmed/challenged/unresolved results. Validate source IDs and numeric/date assertions where deterministic checks are possible; do not equate valid JSON with factual correctness.
6. Add audit-start, progress, coverage, findings, source links and Critic results to React. Progress is derived from actual stages/items. Display queued/quota/provider/fallback conditions and a real cancel/resume action.

Acceptance: a new fictional bus bundle produces the 30-versus-60-minute conflict using actual configured providers; every requirement has an explicit coverage state. Test invalid JSON, fabricated source IDs, prompt injection within documents, absent models, 429, disconnect and worker restart. Test cloud-disallowed evidence never reaches the cloud adapter. Mock fault injection is allowed in unit tests; separately record the actual live three-model trace or mark it blocked. Update state and stop after Phase 04.
```

## Phase 05

```text
Implement Phase 05 of PolicyGuard AI: human review, clause revisions and approval of exact versions. Read the existing schema/workflow instead of creating a parallel approval system.

Tasks:
1. Let authorized reviewers accept/challenge findings, request clarification or record a negotiated decision with rationale and source/finding references. Record who acted for which party. Never let a model decide policy precedence. Unresolved disputes remain visible.
2. Invoke the configured Repair Writer only from recorded decisions. Draft the requested clause changes, cite the decision basis and explain changes briefly. Preserve original text and show an explicit before/after diff. Model output cannot submit an approval or silently overwrite the contract.
3. Create a new immutable draft version for accepted edits. Re-audit all affected requirements and dependent clauses; if dependencies are uncertain, re-audit the full bounded bundle. Invalidate affected caches/findings and carry unresolved issues forward. Avoid infinite autonomous repair loops.
4. Implement ready-for-approval and approval transactions requiring the authorized representative of each required party for that exact version. Check expected version and readiness server-side. An organization's admin cannot approve on behalf of the other party. Version changes invalidate pending/previous approvals for the new version. Preserve historical approvals on their original versions.
5. Snapshot relevant party profiles, addresses and assignments upon approval. Add version timeline, decision history, revision diff and approval UI.
6. Implement permission-checked Markdown review report, findings JSON and DOCX draft/approved-text export. Include source versions, evidence references, unresolved findings, decisions, approvals, model identities and clear draft/approved status. Never export restricted fields to the other party.

Acceptance: complete a real Repair Writer call from a human decision, re-audit its output and approve the final version using both separate party accounts. Test stale approval submission, duplicate clicks, unauthorized approver, changed profile after approval and concurrent version changes. Export must match the selected version and current user's scope. If live drafting is unavailable, report that gate as blocked rather than replacing it with a hardcoded clause. Update state and stop after Phase 05.
```

## Phase 06

```text
Implement Phase 06 of PolicyGuard AI: live contract avatar chat and the complete frontend journey. Preserve useful existing design while connecting every required action to real backend behavior.

Tasks:
1. Implement deterministic authorized lookup for reliably recognized profile facts, contacts, assignments, dates and saved audit status. These requests should not require a model. Return record/version references.
2. Implement contract/version-scoped retrieval chat with the configured Llama Explainer. Submit generation to the shared worker scheduler, stream real events/output and allow cancellation/reconnect. Keep the short-answer output/context budget. Retrieve only permitted evidence; validate citations before final presentation. If evidence is insufficient, explicitly say what is missing.
3. Store chat history by user/access scope and contract/version. Prevent one party's private chat or sources from appearing to another. Cache using source versions, access scope and model/prompt configuration; reauthorize on every hit. Distinguish direct lookup, fresh generation, cache and fallback in the UI.
4. Add selected-version context and proposed/approved/superseded labels. Clarify that service performance needs operational evidence: a contract alone cannot prove a late bus or absent guard.
5. Complete responsive React screens: login, dashboard, organization profile, employees, contracts/avatars, source documents, audit/coverage, review/diff, approvals/history, chat, exports and provider status. Use ivory backgrounds, forest green and lime accents, readable typography and lightweight avatar graphics. Support keyboard access and real loading/empty/error states. Do not use paid assets or animated avatars.
6. Wire an end-to-end fictional demo journey. Suggested question chips must trigger real authorized operations. No fabricated dashboards, fake live output, simulated progress or buttons that only show success toasts.

Acceptance: through the browser, create/upload/audit/review/revise/approve/ask/export one contract; inspect a citation; switch contracts and versions; test a question with no evidence. Confirm source and cache isolation after revocation. Capture actual browser evidence if tools exist; otherwise document the exact unperformed manual check. Show the actual Explainer model run so the complete lifecycle can contain five distinct generation models. Update state and stop after Phase 06.
```

## Phase 07

```text
Implement Phase 07 of PolicyGuard AI: speed, resilience and verified offline readiness. Optimize measured bottlenecks while preserving coverage, correctness and access checks.

Tasks:
1. Implement/run a repeatable target-laptop benchmark. Record hardware, OS, versions, model digests, provider/profile, document sizes and token budgets. Measure five cold chat runs, at least twenty warm runs, database lookup, queue acknowledgement and chat during an active audit. Record first useful text, total/queue/load/inference time, memory and failures. Separate hybrid from offline results.
2. Compare with architecture targets: p95 database lookup ≤1s; queue acknowledgement ≤1s; warm first useful chat text p95 ≤3s; short cited completion p95 ≤15s at ≤128 output tokens; initial extraction/audit/critic ≤5min for ≤1,500 total input words and ≤10 requirements, including model loading. These are targets, not guaranteed outcomes. Report p95 method and sample counts.
3. Tune measured issues through deterministic lookups, versioned caches, evidence/output budgets, batched audit stages and warm-model policy. Enforce one local generation at a time and chat priority between stages. Report unavoidable in-flight blocking. Never silently skip requirements or weaken permission checks for speed.
4. Implement/recheck bounded 429 retry, quota-wait scheduling, cancellation, missing-model handling, provider recovery, worker lease recovery and idempotent checkpoints. A long quota wait must release the worker. The UI must remain responsive.
5. Install/test the offline Auditor phi3:mini and Repair Writer granite3.3:2b on the target machine when storage permits. Run the full core lifecycle with network disabled after all required packages/weights are downloaded. Ensure no hidden external embedding or telemetry dependency. Missing offline weights must show not-ready, not silent success.
6. Test version/cache invalidation, membership revocation, private source output, prompt injection and interrupted job recovery. Confirm secrets and private records are absent from tracked files.

Deliver docs/PERFORMANCE_REPORT.md and docs/OFFLINE_RUNBOOK.md with raw-result locations, exact commands and honest misses/blockers. If you are on a remote host, supply the executable laptop benchmark and leave laptop results pending. Unit-test simulations do not establish actual offline inference. Update state and stop after Phase 07.
```

## Phase 08

```text
Implement Phase 08 of PolicyGuard AI: evaluation and final semester handoff. Read the acceptance ledger and fix remaining implementation defects before declaring completion.

Tasks:
1. Create 30 fictional labelled scenarios in 10 document bundles, three scenarios each. Use four bundles for development and six held out; keep related documents in one split. Include transport, security, maintenance and a non-school organization. Cover conflicts, missing/ambiguous terms, unsupported questions and revisions. Provide human-reviewable labels and source evidence; do not claim independent human validation if no person has reviewed them.
2. Create an evaluation runner for the five-model lifecycle, a single-model baseline and a no-Critic ablation. Hold evidence/retrieval and task budgets constant where possible. Record model IDs, prompts, budgets, failures and per-case results. Do not tune on the held-out set. Schedule within Free quotas and never upgrade or buy credits to finish evaluation.
3. Report extraction field accuracy, finding precision/recall, citation support, abstention, revision quality and latency. Include scoring rules, denominators, raw outputs and limitations. If runs cannot complete, publish the actual partial results and pending counts; never invent scores or extrapolate them as completed results.
4. Verify clean installation/startup from the documented commands, database migration/seed, frontend build, API tests and the real end-to-end browser journey. Include a school bus conflict, separate contracts for the same parties, two party accounts, an unauthorized account and a hotel contract. Record a complete actual five-model lifecycle and an actual offline lifecycle, or mark the corresponding acceptance gates pending.
5. Finalize README, setup troubleshooting, architecture, model/license inventory, environment template, API guide, evaluation report and a concise five-minute demo script. Align proposal/webpage/poster text if those source files exist: remove obsolete paid-provider/runtime claims, retain factual scope and do not claim unmeasured performance. Do not overwrite unrelated files or regenerate a poster image without a separate need.
6. Produce a requirement-to-feature-to-test matrix and a release status of READY or NOT READY with specific outstanding gates. Provide local Git commands if useful; do not push/deploy/publish automatically. Ensure no secrets, real personnel data, database files, downloaded model weights or large generated logs are included in a distributable source bundle.

Acceptance: release readiness is supported by actual command/run evidence, all mandatory gates are accounted for, installation is reproducible and remaining limitations are stated plainly. A polished interface alone is not completion. Update docs/PROJECT_STATE.md with the final status and stop.
```

## Resume prompt

```text
Continue the existing PolicyGuard AI project from its actual current state. Read applicable AGENTS.md, docs/PROJECT_STATE.md, docs/DECISIONS.md, docs/ARCHITECTURE.md and docs/ACCEPTANCE.md, then inspect git status and relevant code. Do not recreate the project, delete changes or repeat completed downloads.

Identify the last requested phase and its unfinished acceptance checks. Continue that phase, repairing necessary prerequisites. Preserve the Groq Free + Ollama architecture, strict no-paid-service requirement, real model accounting, access isolation and source/version controls. Do not treat a previous assistant's completion claim as evidence; inspect the recorded command results and run the missing focused checks.

If execution is remote, do not mistake its localhost or hardware for the Lenovo T480s. Never ask me to paste API secrets in chat. Continue independent implementation if live verification is blocked, while marking it honestly. Update project state and stop when this phase is complete; do not start another phase without its prompt.
```

## Repair prompt

```text
Repair the current PolicyGuard AI failure without changing the agreed architecture or rebuilding the whole repository. Read project state, architecture, applicable instructions and the latest error evidence below. Reproduce the failure when possible, identify its cause, make the smallest complete fix and verify the user-visible behavior plus relevant regression risks. Preserve existing data and unrelated edits. Do not hide a provider failure behind mock output, disable authorization or introduce a paid dependency. Update project state with the root cause, changed files, actual checks and any remaining blocker.

Error/failed step to investigate:
[Paste the exact error and the command or UI action here. Remove any secrets first.]
```

