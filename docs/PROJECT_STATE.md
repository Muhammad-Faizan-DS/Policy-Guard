# PolicyGuard AI — project state

Updated 24 November 2026. **Release decision — NOT READY.** Phase 08 scored all 12 development and 18 held-out scenarios. The frozen Auditor matched 15/17 held-out finding labels. The author supplied the labels and all required revisions fell in development. Phase 07 measured cited-answer latency above target and whole-machine disconnection remains unverified. [Evaluation report](EVALUATION_REPORT.md) · [Acceptance ledger](ACCEPTANCE.md) · [Release gates](RELEASE_STATUS.md)

## Current authority and requested work

The user's latest instruction supersedes the previous development plan: use the newly supplied architecture/build pack. The active specification is [ARCHITECTURE.md](ARCHITECTURE.md), version 3.0, copied byte-for-byte from the supplied pack. [Master prompt](../policyguard_build_pack/CODEX_MASTER_PROMPT.txt) defines the setup and phase gates. The phase sequence below is the **new 00–08 sequence**, not the older 0–6 plan.

Current work covers Phase 08 of the supplied build pack. The avatar answers from authorized records and selected-version sources. Five actual generation models contributed to a fictional contract lifecycle; final evaluation/release acceptance remains gated. [Phase 06 report](PHASE_06_CHAT.md) · [Phase 07 report](PERFORMANCE_REPORT.md) · [Phase 08 report](EVALUATION_REPORT.md)

Repository: `C:\Users\hafiz\OneDrive\Desktop\gen ai\compliance-audit-agent`.
Remote: `https://github.com/Bilal191919/langgraph-compliance-audit-agent`.
Active branch inspected: `codex/development-2026-10-09`.
Working tree contains earlier tracked edits and untracked files. They were preserved; no reset, stash, commit, push or deletion was performed for this handoff.

## Product contract

- General B2B contract/policy review; school with seven service categories is the primary demo and hotel is a second industry.
- Separate party accounts, organizations, employees, private/shared fields and explicit contract access.
- One avatar per individual contract; multiple agreements between the same organizations remain isolated.
- Immutable sources, source-section inventory and per-requirement coverage; independent critic checks actual evidence.
- Human decisions, proposed clauses, new versions, re-audit, exact-version approvals from both parties and profile snapshots.
- Authorized cited avatar answers, deterministic factual lookups, exports and durable progress/events.
- Fictional demo data. Registration evidence is not government verification; approval records are not electronic signatures; no legal-certification claim.

## Runtime and cost contract

Target: React/TypeScript/Vite, FastAPI, SQLite/SQLAlchemy/Alembic, LangGraph, local Chroma/MiniLM and one local worker. Streamlit remains optional legacy/developer tooling. No mandatory paid service, Redis, Celery, hosting or Docker.

| Role | Initial hybrid target | Offline target |
| --- | --- | --- |
| Extractor | Ollama `qwen2.5:3b` | Same |
| Auditor | Groq `openai/gpt-oss-120b` | Ollama `phi3:mini` |
| Critic | Ollama `gemma3:4b` | Same |
| Repair Writer | Groq `openai/gpt-oss-20b` | Ollama `granite3.3:2b` |
| Explainer | Ollama `llama3.2:1b` | Same |

These are the supplied design candidates. Live Phase 00 outcomes are recorded separately in `docs/PILOT_REPORT.md`; a configured mapping is not readiness evidence. Hybrid means five models across four families; offline candidates span five families. The complete audit/revision/explanation lifecycle must demonstrate actual distinct models. Embeddings are excluded from that count.

The new cloud path defaults to disabled and requires a backend-only key, an operator's Free-plan confirmation and all applicable organization/contract/document permissions. The key and user-confirmed Free flag are now stored locally. Fixture permissions were enabled only in the authorized Groq pilot process; permanent application-cloud permissions remain unchanged. Both role pilots passed without any plan upgrade or paid fallback. Existing optional Gemini support is legacy code, not an approved provider for v3. Pilot policy flags concern fictional evidence only and are not application authorization.

## Existing repository inventory

| Existing material | Treatment under v3 |
| --- | --- |
| Python FastAPI API, Streamlit UI, LangGraph agent, Ollama/Gemini factory | Inspect/reuse compatible parts; not the v3 frontend/provider implementation |
| `domain/`, `storage/`, `rag/` evidence/version/citation code | Reuse candidate; v3 organization/contract access controls still required |
| `auditing/`, `ui/audits.py`, structured audit routes | Earlier unfinished phase work preserved; not a verified v3 queued multi-model audit |
| `requirements.txt` | Broad lower bounds; no dependency lockfile found in inspected file inventory |
| React/Vite frontend, SQLAlchemy/Alembic application schema, persistent worker, Groq router | Not present in the inspected repository structure; implement in the appropriate new phase |
| Existing tests and `logs/phase1`, `logs/phase2` | Historical evidence only; no old pass count establishes v3 acceptance |
| Existing documents, demo media, `.env`, application databases and source archives | Preserve; do not overwrite or delete during migration |

No applicable `AGENTS.md` was found in the inspected repository/ancestor instruction paths. Phase 00 confirms the local Lenovo ThinkPad T480s, i7-8550U, approximately 16 GB installed RAM and Intel UHD 620. Doctor captures installed model digests and available RAM/disk. Existing dependency consistency and focused legacy regression checks passed; see the pilot report for exact evidence. Groq model access is verified; full offline readiness and final laptop performance targets remain unverified.

## New phase ledger

| Phase | Deliverable | Status |
| --- | --- | --- |
| 00 | Inventory, hardware/provider diagnostics, model configuration and real feasibility pilot | verified for development feasibility; Llama 8B quality and both offline candidates checked; speed targets remain unmet, final performance is Phase 07 |
| 01 | Reproducible scaffold, schemas, database, worker and events | verified — 29 October; clean install, 16 checks, production build, real restart and browser diagnostics |
| 02 | Authentication, both-party profiles, contracts/avatars and access isolation | verified — 30 October; 27 backend checks and real Edge browser journey |
| 03 | Immutable ingestion, citations and permission-scoped retrieval | verified — 31 October; 48 backend checks, real MiniLM/Chroma, two browser journeys, immutable versions, private-source denial and worker recovery |
| 04 | Model adapters, routing, queued three-model audit and coverage | verified — 1 November; real Qwen/Groq/Gemma CLI and Edge audit traces, 66 backend checks, 10 final targeted checks, 40 pilot regressions; explicit partial-scope/manual-review boundaries |
| 05 | Human decisions, revisions, re-audit, both-party approvals and exports | verified — 5 November; actual Repair Writer and full re-audit, separate-account approvals, scoped exports, final 22 foundation/review checks |
| 06 | Cited avatar chat and full React journey | verified for the hybrid development journey on 7 November. Five actual generation models, scoped citations, missing evidence, two-party approval and revocation verified |
| 07 | Measured performance, recovery and verified offline lifecycle | in_progress — offline browser lifecycle and clean benchmark passed under process/browser egress restrictions; hybrid and offline profiles each completed 5/5 cold and 20/20 warm; cited-answer timing target missed; one of two uninterrupted offline browser audits exceeded five minutes; whole-machine disconnect pending |
| 08 | Evaluation, reproducibility, final acceptance and handoff | verified for semester handoff with a NOT READY decision. All 30 cases scored. Clean install/build/seed, worker restart, two-policy hybrid lifecycle and local-only provider lifecycle passed. Overall release acceptance depends on A17 and A18. |

## Completed handoff changes and checks

- Read the supplied architecture, master prompt, start instructions and phase sequence.
- Inspected current branch/status, source tree, existing requirements and previous architecture.
- Imported 15 supplied files into `policyguard_build_pack/`, checking extraction destinations remain inside that folder and refusing overwrites.
- Compared standalone `ARCHITECTURE (1).md` and `CODEX_PHASE_PROMPTS.md` against their ZIP counterparts using SHA-256: both match.
- Preserved the prior architecture as `docs/legacy/ARCHITECTURE_PRE_V3.md`; verified the backup hash before replacing the active architecture.
- Created this state file, [DECISIONS.md](DECISIONS.md) and [ACCEPTANCE.md](ACCEPTANCE.md); added a supersession notice to README.

## Phase 00 implementation and evidence

- Added `scripts/doctor.py`/`doctor.ps1`, `scripts/pilot.py`/`pilot.ps1`, shared safe configuration helpers, exact mappings in `config/models.yaml`, disabled cloud defaults in `.env.example`, and pinned direct dependencies in `requirements-phase00.txt`. Actual `.env` was not changed.
- Added `docs/PHASE_00_SETUP.md`, `docs/MODEL_INVENTORY.md`, measured `docs/PILOT_REPORT.md`, preserved model license texts and selected synthetic raw traces under `docs/pilot_evidence/`.
- Ran `python scripts/doctor.py` on the actual T480s. Latest inventory: 27 October, Ollama 0.40.8, no loaded model before testing, no configured Groq key. Hardware/available memory/disk and full installed digests are recorded.
- Focused `python -m pytest tests/test_phase00.py -q`: 30 passed. Legacy evidence/structured-audit/interface selection: 59 passed, two deprecation warnings. `python -m pip check`: no broken requirements. PowerShell wrappers verified.
- Live Qwen extractor `bus-v1`: four schema-readable but incomplete outputs, all rejected. Revised `bus-v2`: one cold + three warm requests passed the small fixture. Original failed trace retained.
- Live Gemma critic: one cold + three warm requests passed; original sources independently contradicted the deliberately incorrect proposed finding. Zero reported VRAM allocation for both measured local candidates.
- Llama 1B explainer was tested with two prompts (eight real requests): baseline omitted policy/citations; revised prompt cited both and explained both deadlines, but its main answer still omitted the policy comparison. All eight failed validation; no truncation. The later 3B comparison below also failed acceptance; neither result was erased.
- All three primary local weights were downloaded sequentially and their digests/licenses preserved. Twenty actual local responses across three IDs; eight fixture-accepted outputs across two IDs. These are repeated development examples, not general accuracy or five-model lifecycle evidence.
- Final focused test run after the Llama prompt revision: 30 passed in 0.81 seconds (`logs/v3-phase00/tests-oct27.txt`). At that checkpoint Groq was blocked with no catalog/inference requests; the 29 October live follow-up below resolves that access block. Offline Phi/Granite weights remain absent. No model substitution or paid fallback.

## Exact next action

Phase 07 remains active. The offline Edge lifecycle and a clean offline benchmark are verified under the documented process/browser egress restrictions; source-scope scan reports no findings. Both hybrid and offline benchmark profiles completed their sample, cache and injection checks. The 15-second answer target and one of two five-minute offline audit observations remain unmet; arrange the machine-wide disconnected run before changing acceptance status. [Performance report](PERFORMANCE_REPORT.md) and [offline runbook](OFFLINE_RUNBOOK.md).

## Phase 04 checkpoint — 1 November

Handoff finalized 4 November: both existing account/source browser regressions passed in 58.6 seconds, completing three successful browser journeys alongside the new audit journey. Saved final evidence in `phase04_evidence/`; no further model calls or application changes were needed to close this check.

- Added immutable shared version bundles, typed bounded Ollama/Groq adapters, central live permission and quota/fallback routing, persisted LangGraph extraction/audit/independent-Critic stages, per-section inventory and per-requirement coverage, actual model provenance and the connected React audit/citation/history/cancel/resume UI.
- Applied additive migration `0004_audits` after a consistent SQLite backup. Existing records, source bytes, secrets, legacy code and working-tree changes are preserved. Normal app cloud consent remains disabled; real model checks use isolated fictional records only.
- Full backend regression: **66 passed**, 387.81 seconds. Pilot configuration/tooling regression: **40 passed**, 3.15 seconds. Production build and dependency consistency passed. The workflow kill/restart check uses actual owned subprocess termination with scripted model output; real provider checks are recorded separately.
- Real CLI `audit-v2` confirmed the policy's 30-minute versus contract's 60-minute conflict with Qwen 3B, Groq GPT-OSS 120B and Gemma 4B, finishing at human review in 91.03 seconds. The first rejected Gemma source-ID trace remains preserved. Browser `audit-v2` correctly withheld complete coverage when Qwen confused contract scope with policy extraction completeness; `audit-v3` removes that unrelated extractor input and clarifies its scope without forcing completeness.
- Final `audit-v3` Edge journey passed: actual UI-started three-model audit, 2/2 sections and 1/1 requirement complete, confirmed 30/60 conflict, source citation, 390px mobile layout and unrelated-account denial. Recorded audit/UI observation: 86.174 seconds; full test suite including service startup: 1.8 minutes. Ten post-prompt workflow checks passed in 143.33 seconds. Desktop/mobile screenshots were inspected. See `PHASE_04_AUDITS.md` and `phase04_evidence/` for exact evidence and limits. No general accuracy, large-document exhaustive coverage, full offline readiness or release claim follows from the bus fixture.

## Phase 03 checkpoint — 31 October

- Added immutable source uploads/downloads, bounded PDF/DOCX/TXT parsers, source-section inventory and deterministic citations, actual local ONNX MiniLM/Chroma retrieval, durable ingestion/search jobs, cancel/resume and idempotent index rebuilding. Migration `0003_sources` was applied after a SQLite-consistent backup; existing accounts and source code were preserved.
- Explicit MiniLM setup completed with pinned archive/hash verification after the previous download disconnected. Partial downloads now survive disconnects; runtime never fetches weights. Private sources, model files, credentials and runtime databases remain ignored by Git and the legacy Docker build context.
- A real multi-version browser test exposed Chroma state failure across API/worker processes. Fixed by routing all index reads/writes through the one worker, protected by both a lifetime OS lock and fenced database leases. Search results store IDs and resolve text through current SQL permissions at read time. Source search jobs are owner-private.
- Final backend suite: **48 passed**, 233.01 seconds; one dependency deprecation warning. Real MiniLM/Chroma were used for retrieval; faults were injected for interrupted-write recovery and network-download interruption. A separate process verified exclusive worker ownership.
- Final Edge suite: **2 passed**, 57.1 seconds including service startup. Actual API/worker/frontend journey covered accounts, profiles, invitation acceptance, file upload, preserved originals, v1/v2 citations/search, private-document denial, mobile navigation/sign-out and 390px layout. Production build and dependency consistency passed; screenshots were inspected. Test-owned services stopped after verification.
- Failed locator, cold-start assertion and cross-process Chroma runs are retained in local logs. Final evidence and boundaries are in `PHASE_03_SOURCES.md` and `phase03_evidence/`. Parsing inventory remains `not_processed`; no audit coverage or full-system readiness is claimed.

## Phase 02 checkpoint — 30 October

- Added central session/CSRF/live-membership authorization, immutable shared/private profiles, employee/office management, memberships/revocation, individual contracts/invitations/assignments and separate party cloud consent. Private registration evidence supports bounded uploads, immutable bytes/hash, authorized downloads and manual evidence-review status.
- Added connected React login, profiles, employees/offices, account access, contract creation/list/detail and party assignment/acceptance screens. Stable per-contract visual avatars; unrelated accounts see no agreements.
- `python -m pytest backend/tests -q`: 27 passed in 175.98 seconds, one existing dependency deprecation warning. `npm run build` passed. Real Edge browser journey passed (9.8 seconds; 21 seconds including startup), including partner/private-field isolation and mobile overflow check. Built-in browser failed initialization; pinned Playwright used installed Edge instead.
- Backed up the existing live v3 SQLite database before migration `0002_parties`. Added fictional school records for all seven service categories, a second separate transport contract, hotel cleaning and an unrelated organization. Existing credentials and records preserved. Local demo credentials: `.runtime-v3/demo-accounts.json` (ignored).
- New pilot validator checks plus existing pilot regressions: 47 passed. Grounding experiments v1–v4 are separately recorded under logs; earlier baselines unchanged. Phase 00 remains blocked pending a reliable explainer/offline verification.
- Reproducible instructions and limitations: [PHASE_02_ACCOUNTS.md](PHASE_02_ACCOUNTS.md). No full audit, approval, chat or release claim follows from these checks.

## Llama 3B follow-up — 29 October

- Added a narrow `--candidate-model llama3.2:3b` local explainer override and optional `--explainer-suite`; the configured model map is untouched. One cold + three warm requests use the exact 1B `bus-v2` input hash and budgets, followed by five frozen single-request development examples.
- Actual model `llama3.2:3b`, installed digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`, Q4_K_M. Nine HTTP 200 responses, no truncation; runner exited 2 for failed validation. Cold baseline 31.135 seconds; warm baseline 9.0043–10.0268 seconds. Reported loaded size 2,330,848,131 bytes, zero VRAM; no whole-process peak or p95 claim.
- Baseline 0/4: answer omitted 30/60, although explanation/citations were correct. Additional numeric/citation screening originally passed 4/5; source review found only three basic factual comparisons acceptable. Equal-deadline output wrongly denied a stated unit, and hotel output contradicted itself. The missing-deadline case was a checker false negative, corrected with four wording-regression tests; original trace is unchanged.
- Final tooling checks: 40 passed in 2.34 seconds. Post-test doctor confirms target T480s, Ollama reachable and zero loaded models. Raw response, separate coding-assistant review and model notice are preserved; see `docs/LLAMA_3B_VERIFICATION.md`.
- Combined counts: 37 generated responses/six IDs; 32 original repeated-baseline responses with 16 baseline-accepted outputs/four IDs, plus five separately prompted development-screen responses. These are not five approved models or an application lifecycle pass. Earlier Groq checkpoint counts below remain historical.

## Groq follow-up — 29 October

- The user confirmed Free and authorized checking their locally supplied key. The key was moved from `.env.example` into ignored `.env` in the prior turn; the example is blank. No key or private business data appears in evidence.
- Authenticated catalog and actual generation passed for `openai/gpt-oss-120b` (auditor, 4/4) and `openai/gpt-oss-20b` (repair writer, 4/4). Both CLI invocations exited 0. All responses had the exact requested model, valid schema/citations and no truncation. The auditor found the 30/60 conflict; the writer proposed 30 minutes.
- Tests used temporary process-level cloud/fixture permissions and no paid fallback. User-confirmed Free status is not independent billing verification. The Phase 01 app still has no inference adapter; its cloud-disabled status is expected.
- Redacted traces and refreshed inventory are preserved under `docs/pilot_evidence/`; see `GROQ_VERIFICATION.md` for exact files/timings. Fresh inventory confirms Ollama reachable, zero loaded models, existing Llama 3B available and offline Phi/Granite absent.
- Combined measured generation: 28 responses across five IDs, 16 accepted fixture outputs across four IDs. Llama remains the failed candidate, so this does not pass the five-successful-model lifecycle gate.

## Phase 01 implementation and evidence — 29 October

- New isolated `backend/app` FastAPI application, `frontend` React/TypeScript/Vite shell, `.venv-v3`, complete pinned Python/npm locks and PowerShell startup/supervisor scripts. Legacy code, environment, databases and model evidence are preserved; no commit/push.
- Explicit Alembic revision `0001_foundation`: 33 application tables across all architecture record groups. Foreign keys, named uniqueness/check constraints, SQLite WAL and short write transactions. Schema drift check passed. Future business DTOs do not expose CRUD before authorization.
- Token/origin-protected development counter jobs; transactional idempotency, a global worker lease, fenced job leases, heartbeat, retry/backoff/exhaustion, cancellation, atomic progress/checkpoints and persistent SSE IDs. Missing models do not block database/queue access. No model generation adapter or cloud request is implemented.
- Final `python -m pytest backend/tests -q`: **16 passed**, one Starlette TestClient deprecation warning, 16.44 seconds (`logs/v3-phase01-tests.txt`). Dependency `pip check`: no broken requirements. A second empty `.venv-v3-check` installed the entire lock and passed the then-current 15 checks (`logs/v3-phase01-clean-install.txt`, `logs/v3-phase01-clean-tests.txt`); the final added check rejects identical contract parties.
- `npm ci --no-audit --no-fund` installed 25 packages from the lock; `npm run build` passed strict TypeScript and production compilation (`logs/v3-phase01-npm-ci.txt`, `logs/v3-phase01-build.txt`). No frontend credentials or downloaded weights were bundled.
- `python scripts/smoke_v3.py` exited successfully: two migrations + two seed runs on a fresh directory; actual worker killed after step 2; replacement completed all 12 steps on attempt 2, sum 78, 12 checkpoints, 17 persistent events, one completion; reconnect missed/duplicated zero events. Duplicate submissions reused the same job; conflicting payload returned 409. No inference calls. See `logs/v3-phase01-smoke.txt` and the sanitized [result](phase01_evidence/restart-smoke.json).
- The first smoke run's assertions passed but temporary-folder deletion encountered a Windows SQLite file lock. The final runner retains isolated evidence under ignored logs and exits cleanly; it terminates only its owned processes. This is recorded separately from the successful final result.
- Optional launcher actually started API/worker/frontend and stopped its owned children. Browser verification showed real database Ready, worker Online, overall Degraded, installed/unverified local models and blocked Groq. Real diagnostic completed 12/12 with sum 78; repeat retained ID/attempt, cancellation stopped another job after one step, and reopening by ID after reload replayed persisted events. After shutdown the UI correctly marked health stale/Unknown. Screenshot: `logs/v3-phase01/browser-completed.png`.
- Verified runtime/credentials, virtual environments, frontend build/dependencies and logs are Git-ignored. Startup ports 8765/5173 were no longer listening after supervisor shutdown. Services are stopped at handoff. See [installation/startup guide](PHASE_01_FOUNDATION.md).

The current open gates are target-laptop performance and whole-host disconnection. The held-out comparison is complete. [Acceptance ledger](ACCEPTANCE.md)
