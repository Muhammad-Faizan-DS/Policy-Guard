# Phase 04 — version-bound three-model audits

Tests recorded 1 November 2026; handoff finalized 4 November 2026. **Verified within the bounded scope below.** The pipeline binds an immutable contract draft and shared policy versions, extracts requirements with Qwen, audits them with Groq, and obtains an independent Gemma assessment. Completion means **human review required**, never approval. Later phases remain separate.

**5 November follow-up:** the former partial-window implementation below has been replaced with persisted exhaustive windows. The actual three-window React audit passed, including the late conflict, independent Critic, citations and cross-account denial; 24 final focused checks passed. See [current blocker status and raw evidence](PENDING_BLOCKERS.md). The original evidence below is unchanged; offline verification remains separate.

## Running the application

Use the existing `.venv-v3`, API/worker launcher and accounts from the Phase 01–03 guides. Stop the API and worker before applying an upgrade:

```powershell
.\.venv-v3\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv-v3\Scripts\python.exe scripts/upgrade_v3.py
.\scripts\dev_v3.ps1 -Development
```

Migration `0004_audits` adds version/source bindings, per-audit extraction ledgers, requirement ownership and provider scheduling. The existing local database was backed up before upgrading; accounts, source bytes and earlier code were preserved. Development remains on `codex/development-2026-10-09`; no commit, push or deployment was performed.

Open an accepted contract. Upload indexed **shared** policy and contract documents, select exactly one contract draft and at least one policy under **Version-bound audit**, then create a version and start its audit. The panel shows persisted section/requirement states, findings, independent Critic judgments, actual models and authorized source citations. Failed/cancelled latest runs can resume; historical runs remain readable. A new run does not overwrite the previous evidence.

Cloud remains disabled in the normal application configuration. To use Groq on an authorized bundle, the operator must enable `PG_CLOUD_ENABLED=true`, retain the ignored `GROQ_API_KEY` and `GROQ_FREE_PLAN_CONFIRMED=true`, and restart API/worker. Both organizations and both accepted contract parties must independently permit cloud processing in their existing UI controls, and every selected document must have upload-time cloud permission. A key alone is insufficient. The live verification below enables these flags only in an isolated fictional runtime. It does not change the user's application consent or independently verify their billing tier.

## Implementation and boundaries

- Typed output schemas validate enums, lengths, exact source quotes and supplied source IDs. Each provider attempt records requested/actual model, input/source hashes, prompt version, validation, timing and normalized usage/errors. Internal model reasoning is not stored. Failed output remains rejected evidence, not a successful finding.
- Ollama checks installed tags and completion capability, streams bounded NDJSON, uses configured context/output budgets and unloads after generation. Groq uses only `openai/gpt-oss-120b` or `openai/gpt-oss-20b`, strict JSON schema, low reasoning effort and bounded non-streaming responses. Provider response data is capped at 256 KiB and generation at 120 seconds. At most two schema/evidence repair calls follow an initial response; transient failures are durably scheduled and bounded per stage/input/retry epoch.
- The router checks current membership, accepted contract access, shared immutable source integrity, operator settings and every consent before transmission. Private documents cannot enter a shared version. Cloud-denied stages require an explicitly verified, installed configured local fallback; `verified_fallback_models` is empty while Phi/Granite are unverified/absent. No silent substitute, download or paid provider is used.
- A single worker owns Chroma and generation. SQLite quota reservations account conservatively for input/output size, enforce spacing, honor Retry-After and record rate-limit resets. Quota waits release the job lease. Eligible local fallback is selected only after explicit configuration and a successful catalog check. No network call is made inside a database write transaction.
- LangGraph uses a local SQLite checkpointer and job ID as thread ID. SQL stage checkpoints make local effects idempotent; completed valid model output can be reused after restart. A remote call interrupted before recording its result may be repeated, so this is not an exactly-once provider guarantee. Hosted LangSmith tracing is disabled for the workflow.
- Every source section has an extraction state and each extracted requirement has one independent coverage row. Uncertain extraction, failed processing or unprocessed sections prevent a full-coverage flag. Supporting evidence documents remain explicitly `needs_review`; automated comparison currently consumes policies and the contract draft.
- Each requirement is assessed separately. For the small bounded draft the comparison searches **all contract chunks**, beyond a retrieval top-k, before permitting `missing`. For drafts exceeding six chunks or 1,800 UTF-8 bytes in the comparison window, the scope is explicitly partial: `missing` is rejected and Critic/coverage remains unresolved/needs-review. The current implementation does not promise exhaustive large-document semantic audit. Oversized prompts fail rather than silently truncate.
- The Critic receives original policy/contract evidence without the Auditor's conclusion. The application then compares classifications and persists confirmed/challenged/unresolved. Numeric assertions must exist in the supplied evidence; a narrow replacement-bus deadline check also rejects contradictory comparisons. These checks are not general semantic correctness or legal certification.
- Progress comes from committed stages and actual stream events. Cancellation is cooperative at stage/stream boundaries; a non-streaming call can take until the bounded provider timeout to stop. Cancelled or exhausted jobs leave the version review-required and retain completed work. Resuming resets failed processing and uses a new retry epoch.

## Reproduce verification

```powershell
.\.venv-v3\Scripts\python.exe -m pytest backend/tests -q
.\.venv-v3\Scripts\python.exe -m pip check
.\.venv-v3\Scripts\python.exe scripts/smoke_phase04.py
cd frontend
npm run build
$env:PG_E2E_PHASE04='true'
npx playwright test
Remove-Item Env:PG_E2E_PHASE04
```

The smoke script creates an isolated fictional database, uploads real TXT sources through the API, indexes them with the real local MiniLM/Chroma worker, and calls the configured providers. It records the current fixture pointer under ignored `logs/v3-phase04/current.json`. The opt-in Edge suite uses that fixture, starts its own API/worker/frontend, and triggers another real audit from React. Do not point these scripts at real customer records. Normal browser regression uses `scripts/prepare_phase02_smoke.py` and leaves cloud disabled.

## Recorded evidence

- Initial real `audit-v1` run: Qwen and Groq succeeded, but Gemma used `policy`/`contract` as citation IDs instead of supplied `P1`/`C1`. All three invalid Critic attempts were rejected; the run failed with `model_retry_exhausted`. Original output remains preserved.
- Fresh `audit-v2` run: prompts explicitly require dictionary keys and the provider schema enumerates only the supplied IDs. Validators were not relaxed. The actual models were `qwen2.5:3b`, `openai/gpt-oss-120b`, and `gemma3:4b`; all three returned accepted cited output. The 30-versus-60-minute conflict was confirmed, section inventory and requirement coverage completed, and the run stopped at `waiting_review`.
- That CLI audit took 91.03 seconds, including queue/workflow work; provider times were approximately 32.12 / 2.26 / 50.46 seconds. This single development observation is not a p95, cold/warm benchmark or general accuracy claim.
- Scripted tests are distinct from real inference: malformed/oversized/disconnected responses, fabricated citations, malicious document instructions, missing weights, cloud denial/revocation, 429 scheduling/fallback and uncertain extraction are injected fixtures. The restart test actually kills an owned worker process after its Auditor checkpoint and resumes the persisted graph in a replacement process; model outputs in that test are scripted.
- A subsequent real browser `audit-v2` run found correct requirements/conflict but Qwen marked extraction incomplete because it interpreted an unrelated `complete_contract_scope=false` field. The UI correctly displayed unresolved inventory and incomplete coverage. That trace is retained in `phase04_evidence/browser-v2-incomplete.json`. `audit-v3` removes assessment-only fields from extractor input and defines completeness over the supplied policy text; it does not override the model's completeness value.
- Final real Edge `audit-v3` passed: 2/2 source sections, 1/1 checked requirement, independent confirmed conflict, exact policy citation, 390px layout and unrelated-account 404. Three actual models succeeded without errors. `browser-v3-accepted.json` contains the UI/API result, and `browser-v3-model-trace.json` retains structured outputs, usage, timings and actual streamed-event counts. The audit/UI observation was 86.174 seconds; the full browser suite including service startup took 1.8 minutes. Desktop/mobile screenshots were visually inspected.
- Full backend regression: **66 passed in 387.81 seconds**. After the final prompt change, **10 targeted workflow checks passed in 143.33 seconds**. Pilot tooling/configuration: **40 passed in 3.15 seconds**. TypeScript/Vite build and `pip check` passed. The initial adapter-test parametrization hit Windows' environment-variable length limit; short test IDs fixed that harness issue, with eight adapter tests subsequently passing. An initial browser label locator timed out; the role-based locator fixed it without changing application behavior. Failed logs remain under ignored `logs/`.
- Evidence lives in `phase04_evidence/`. Llama quality, complete offline/five-model lifecycle, revisions/approvals/chat/exports, performance and final evaluation remain later-phase gates.
- Existing account/source Edge regressions also passed: **2 tests in 58.6 seconds**, covering profiles, invitations, privacy, real indexing/search, immutable versions and citations with cloud disabled. Together with the new audit test, all three browser journeys passed. Results are preserved in `phase04_evidence/browser-regression.txt`. The preserved normal database is at `0004_audits` and normal cloud configuration remains disabled.

## Provider and persistence references

Provider request formats and structured-output restrictions were checked against [Groq structured outputs](https://console.groq.com/docs/structured-outputs), the [Groq API reference](https://console.groq.com/docs/api-reference) and [Ollama chat API](https://docs.ollama.com/api/chat). Local checkpoint/thread usage follows [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and the [SQLite checkpointer package](https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-sqlite/README.md). Valid JSON is only one validation layer; the application's source/coverage checks still apply.
