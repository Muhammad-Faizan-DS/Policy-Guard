# PolicyGuard AI — active decisions

## Prerequisite gate — 4–5 November 2026

The user explicitly directed completion of pending blockers before Phase 05. This supersedes the earlier general sequencing instruction: do not begin Phase 05 while the prerequisite follow-up in `PENDING_BLOCKERS.md` is unverified. Preserve historical Phase 04 evidence and record later failures separately.

Use persisted bounded windows to inspect every contract chunk instead of stopping at the first 1,800 bytes. Per-window absence is not a global missing finding. Aggregate only after all windows finish, retaining disagreement and uncertainty for human review. Ollama receives the full Pydantic schema, including array/string bounds; Groq keeps its separate supported-schema normalization.

The actual v4–v6 runs exposed a passage/global-applicability ambiguity. For multi-window comparisons, `audit-v8` asks for a nullable contract-clause match. Matching quotes must reference exact contract evidence; the application adds the known policy requirement citation. A null match becomes absence only within the fully searched passage. The global result still requires every window and an independent Critic. Preserve failed traces and never reinterpret their coverage as passed.

Select the already installed Llama 8B as the configured explainer after another 9/9 development quality pass. Its measured latency remains above target, so readiness explicitly includes latency pending. Setup may download the architecture's exact missing Phi/Granite weights, but runtime cannot download or automatically mark them ready. Offline candidate verification uses only a fresh fictional runtime with non-loopback connections/DNS denied in the verification process; this is not an OS-wide offline lifecycle claim and does not change production consent or fallback configuration.

## Phase 04 — 1 November 2026

The user's explicit Phase 04 request selects the queued audit phase. Implement and verify it before advancing the phase ledger. Use the existing development branch and preserve the user's working tree, legacy runtime, credentials and failed model traces.

Version bundles are immutable and shared-only; every model call rechecks current authorization and consent. Add local persisted LangGraph orchestration alongside SQL effect checkpoints, not a second Chroma owner. Hosted tracing is disabled. Groq strict JSON output is non-streaming; Ollama content streams are bounded and reasoning is discarded. All accepted and rejected attempts retain provenance.

The Critic judges original evidence before application code compares its classification to the Auditor's. A real first attempt exposed invented source aliases; the revised schema enumerates supplied IDs and the stricter validator remains unchanged. Keep both traces. Incomplete extraction and partial contract scope prevent full-coverage claims. Large drafts and supporting-evidence semantics remain explicit manual-review boundaries rather than being silently treated as complete.

Normal cloud settings stay disabled. Live Phase 04 tests use isolated fictional records with process-level operator permission and explicit fixture-party/source consent. Configured fallback IDs remain unchanged; no local fallback is marked ready without verification. Cancellation, lease exhaustion and resume must update both job and audit/version state. Later revisions, approvals, chat, offline lifecycle and release evaluation retain their own acceptance gates.

## End-to-end authorization — 30 October 2026

The user requested that every component work and authorized necessary development, then asked to continue. Continue the remaining phases without another permission gate; record each phase's actual verification separately. Preserve legacy work and pilot failures. No purchase, paid fallback, push or deployment is authorized. Phase 02 uses live membership checks, expiring HTTP-only sessions, CSRF protection and an invitation acceptance boundary before sharing detailed counterparty profiles. Existing fictional fixture parties remain accepted through migration.

Phase 03 uses Chroma's local ONNX implementation of `all-MiniLM-L6-v2`, the specified sentence-transformer model, avoiding a second large PyTorch installation on the laptop. The initially observed home cache later disappeared; checksum-verified setup installed a project-local copy on 31 October after a disconnected download. Embedding input is limited using its actual 256-token tokenizer; chunk targets must fit that limit rather than silently truncating the architecture's indicative 350-token starting point. Runtime embedding downloads are disabled; setup is explicit. SQLite remains the authoritative source/permission store. This choice follows [Chroma's documented default model](https://docs.trychroma.com/docs/embeddings/embedding-functions#default-all-minilm-l6-v2).

Recorded 22 October 2026. These decisions adopt the user's supplied v3 specification; they do not assert implementation or verified provider access.

31 October follow-up: an actual browser sequence exposed stale Chroma state when the API queried while a separate worker indexed a second version (`Internal error: Error finding id`). Keep this failed evidence. All embedded Chroma reads and writes now belong to the one worker process, consistent with [Chroma's process constraints](https://cookbook.chromadb.dev/core/system_constraints/). Search uses a durable owner-private `source.search` job with progress/cancel/resume and SQL authorization before computation, before result persistence and on every result read. A lifetime OS file lock prevents a replacement worker from opening the same embedded index while the old process is still alive, even if its SQLite lease expires. No additional server or hosted index is required.

| ID | Decision | Reason / consequence |
| --- | --- | --- |
| D001 | Architecture v3 replaces the earlier plan | User explicitly directed work to the new files. New phase numbering is 00–08. Old progress does not count as new acceptance. |
| D002 | Reuse the current repository and development branch | Preserve uncommitted code, source data and unrelated artifacts. No destructive reset or duplicate application scaffold at handoff. |
| D003 | Preserve historical documentation, make v3 authority clear | The old architecture is backed up in `docs/legacy/ARCHITECTURE_PRE_V3.md`. Older phase reports/roadmap remain historical, not active instructions. |
| D004 | Follow the master setup gate before Phase 00 | Its explicit instruction is: "Do not start application implementation until I paste Phase 00." All bundled phase prompts are reference material, not simultaneous execution requests. |
| D005 | General B2B contracts with one avatar per agreement | School is the main demo; hotel proves reuse. Category or organization pair alone cannot identify the access/retrieval scope. |
| D006 | React/TypeScript main frontend; modular Python monolith and worker | Existing Streamlit may remain developer tooling. SQLite is authoritative, Chroma rebuildable. Preserve useful modules rather than renaming everything to match suggested paths. |
| D007 | Groq Free + Ollama, no paid fallback | Use the exact initial role/model mappings from architecture. Retain legacy Gemini code without treating it as approved v3 runtime. No current Free-tier or model-access claim until checked. |
| D008 | Cloud disabled until locally configured and permitted | Backend-only key, operator Free-plan confirmation and the most restrictive organization/contract/document policy are required. An assertion or models-list response is not billing verification. |
| D009 | Server-side authorization precedes every business-data operation | Include reads, mutations, downloads, vectors, cached results, exports, chat and event subscriptions. Models never authorize access or approve versions. |
| D010 | Coverage and evidence validation are separate from model confidence | Every source section and requirement needs a processing record. Retrieval failure cannot become a missing-clause conclusion or complete coverage. |
| D011 | Human decisions and two-party approvals are version-bound | New text requires new review/approval. Snapshot relevant profiles on approval. Preserve prior approvals only on their original versions. |
| D012 | Actual measurements and traces govern acceptance | Hardware/model digests, five distinct successful generation IDs, provider calls, offline lifecycle and performance must be measured; old tests and mocks cannot stand in for those gates. |

## Phase 00 implementation decisions — 23 October 2026

- User authorization to start Phase 00 satisfies the setup gate in D004. Work remains on the existing development branch; previous application changes/data are preserved.
- Diagnostics and pilots are separate scripts with no application imports. Five direct pilot dependencies are pinned to installed versions; `pip check` passed. The legacy application requirements remain unchanged. Phase 01 owns application/frontend dependency locking and clean-install verification.
- Use one serialized local generation at a time, four threads, per-role context/output bounds, a 120-second request deadline and no inference retries. Cold means Ollama has no loaded models, not an OS-cache flush. Cloud cold/warm state cannot be controlled.
- Download the three initial hybrid local candidates sequentially after disk inventory. Offline fallback commands are supplied separately; missing fallback weights are blocked checks, not an offline pass. Existing weights are never deleted.
- Qwen `bus-v1` omitted the policy requirement in all four real attempts. Preserve these failed traces. `bus-v2` explicitly asks for each source, including policy requirements and contract obligations; evaluate it as a new development experiment, not an erased failure or held-out accuracy estimate.
- Pilot policy flags apply only to synthetic P1/C1/D1 evidence. Database-backed permissions and source coverage remain future application gates. Model outputs never authorize access or approve revisions.
- Retain supplied model mappings and `unverified` readiness. Report fixture successes, failures, provider blocks and full-lifecycle readiness separately. No automatic paid fallback, provider substitution or model-family count change.

27 October outcome: Gemma passed four independent-critic fixture requests. Llama 1B failed both its initial and revised four-request experiments; the revised output has correct citations and a correct explanation, but its main answer still omits the 30-minute policy deadline. Keep that failure visible. Propose a separately measured comparison with installed `llama3.2:3b`; no mapping change has been made. Twenty real responses represent three model IDs, while accepted fixture outputs represent only two IDs. Phase 00 implementation is delivered with verification blocked, and Phase 01 is not started.

The existing application runtime has not yet been migrated to v3. Do not rewrite authentication-sensitive routes before their requested phase.

## Phase 01 — 29 October 2026

- The user's new Phase 01 instruction authorizes the reproducible foundation. Phase 00 verification blockers remain open; no successful five-model claim or model substitution follows from this work.
- Build lightweight `backend/app` and `frontend` entry points with a separate `.venv-v3` and `.runtime-v3`. The legacy API imports agent/storage infrastructure and uses its prior authorization/CORS behavior; importing it would undermine an isolated foundation. Preserve it intact as a reuse source for later phases.
- Use SQLite WAL, explicit Alembic migrations and short serialized write transactions. A global worker lease plus fenced job leases keeps one active local worker. A real deterministic counter fixture demonstrates crash recovery without pretending to run an audit.
- Business schemas are foundational only. No business CRUD is exposed before Phase 02 authorization. Token-protected development diagnostics have their own synthetic scope, origin checks and header authentication; their token is not a company session or Groq key.
- SSE clients reconnect by persisted event ID and release streams on navigation. Exactly-once effects are limited to the transactional local fixture; remote inference remains a separate later reliability problem.
- Health checks read the local catalog without generating text. All installed model statuses remain unverified, cloud is disabled by default, and missing providers do not stop database/queue operation. Startup scripts bind loopback and do not enable reload subprocesses.
- Full dependency locks belong to this new application. Preserve the legacy environment, source changes, seed data and Phase 00 traces; do not commit or push during this phase.

## Authorized Groq verification — 29 October 2026

The user supplied the local key, confirmed Free and requested live checking. Record `GROQ_FREE_PLAN_CONFIRMED=true` locally; keep the key ignored and the example blank. Enable cloud/organization/contract/document flags only in the pilot process for fictional P1/C1/D1. Both specified Groq models passed four actual requests each, without retries or substitutions. Preserve their successful traces alongside the original blocked evidence. This resolves account/model access for the fixture, not full application routing, independent billing verification, Llama quality or the five-successful-model lifecycle. No additional application phase is authorized by this check.

## Llama 3B candidate comparison — 29 October 2026

The user explicitly requested testing already-installed Llama 3B first. Add a narrow, opt-in local explainer candidate override rather than changing configured mappings. Preserve the exact 1B baseline input and limits, then test five frozen development cases with per-case provenance. All four baseline outputs omit main-answer numbers; additional source inspection exposes two factual errors. Do not approve 3B as a drop-in replacement. Preserve raw screening outcomes and a separate coding-assistant review: one missing-deadline phrase was a checker false negative, while two automated passes contained semantic errors. Fix that checker wording with regressions without rewriting old evidence or claiming model success. Next work should improve source-grounded output structure and semantic validation, not merely raise the token cap or download a larger model. No later phase or new model download was started.

## Phase 05 decisions and verified gate closure 5 November 2026

Functional prerequisites closed before Phase 05: complete three-window audit, Llama 8B development quality with explicit unmet latency, Phi and revised Granite pilots, and a real local audit. Preserve failed model traces. Final latency, held-out accuracy and the complete offline lifecycle remain Phase 07/08 gates.

Reuse existing Decision, RevisionDraft, ApprovalRequest, Approval and ProfileSnapshot records with additive migration 0005_reviews. All writes use exact-version checks and short serialized SQLite transactions. Revision adoption writes a new immutable source and schedules full re-audit; no approval transfers. Distinct assigned representatives approve only their own party. Human acceptance of Critic uncertainty does not rewrite the model judgment.

The actual Groq writer and Qwen/Groq/Gemma re-audit passed the separate-account browser journey. The Critic returned an incorrect not_applicable label; the workflow kept it unresolved and required both parties' explicit acceptance. Record this limitation, not an artificial Critic pass. Final report provenance retains that output.

The SQLite migration drift check reads native foreign-key options because SQLAlchemy omits ON DELETE on added inline references. No foreign-key constraint was removed. Final 22 foundation/review checks and frontend build passed after the full suite's 79-pass/1-reflection-failure run. Normal database backup and additive upgrade preserved every existing table count. Phase 05 is verified for this bounded development scope; stop before Phase 06. See PHASE_05_REVIEWS.md.

## Phase 06 chat and evidence, 7 November 2026

Recognized profile and status questions read authorized records. For clause questions the shared worker uses local Llama 3.1 8B with bounded retrieved evidence, exact source spans and an access-scoped cache. The UI shows model progress and publishes the validated answer. Version and permission checks also cover reopened history, citations and cache hits. Approver lookup uses eligibility for the selected party and the approved snapshot where applicable.

The corrected browser check binds the missing cancellation-fee question to its own job, assistant message and model run. Nine valid runs across five IDs establish the hybrid development journey. The two Llama responses took 91.97 and 75.10 seconds on this run. Performance and full offline lifecycle verification remain Phase 07 work. [Phase 06 evidence](PHASE_06_CHAT.md)

## Phase 07 measurements in progress — 13 November 2026

Keep Phase 07 open. A fresh offline browser fixture passed the local audit/revision/approval/chat/export journey with process and Edge network guards; zero external attempts were logged, but host Ollama/native libraries were outside the Python guard and the host network adapters were not disconnected. The first offline 5-cold/20-warm benchmark timed out after five cold and 17 warm cited answers; preserve that attempt. A clean retry completed all planned chat samples, cache and injection checks. Its 78.58-second cold and 37.46-second warm answer p95s missed the 15-second target. Its audit benchmark elapsed 339.53 seconds with an intentional 63.74-second chat yield. Two uninterrupted offline browser audits took 259.54 and 338.14 seconds, one above the five-minute target. The separate hybrid profile completed five cold and twenty warm samples, cache and injection checks, and its three-model audit; its 36.36-second warm answer p95 missed the 15-second target while the 216.19-second audit met its target. Do not begin Phase 08 or claim release readiness. See `PERFORMANCE_REPORT.md` and `OFFLINE_RUNBOOK.md`.
