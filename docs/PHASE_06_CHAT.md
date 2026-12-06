# Phase 06 contract avatar chat

Phase 06 is verified for private, version-scoped avatar chat and the hybrid development journey. On 7 November 2026 the corrected Edge test completed the hybrid journey with five actual generation models.

## Behavior

The selected contract version bounds every question. Shared source versions are resolved through SQL access checks before the worker queries Chroma; retrieved IDs are intersected with the authorized set afterward. Chat searches at most four passages with a 2,400-byte evidence budget. It does not claim exhaustive audit coverage.

Recognized questions about company heads, official contacts/addresses, assignments, approval dates and saved audit status read authorized records directly. Approved versions use their party-profile snapshots. Private personnel/profile fields are not supplied to chat. A contract without operational evidence cannot establish whether a bus was actually late or someone was absent.

Other questions use the configured local `llama3.1:8b` Explainer through the provider router and the shared worker. The role has a 4,096-token context and 128-token output budget. Phase 07 measured cited answers above the 15-second target. A substantive answer must include exact authorized citations. Invented sources, mismatched quotes and unsupported numbers fail validation. The completed fictional comparison includes a rejected answer in the no-Critic variant. [Evaluation report](EVALUATION_REPORT.md)

The browser shows actual persisted queue/retrieval/model events, received-character counts and a final validated answer. Raw incomplete JSON and internal reasoning are not presented as answers. Event IDs support reconnect; cancellation and explicit retry use existing fenced jobs. Waiting chat has priority between audit/revision provider calls, with persisted stage reuse, rather than preempting in-flight inference.

Chat history belongs to one user and one version/access scope. Cache keys contain the user/access fingerprint, immutable source identities/hashes, version status, current review/decision/profile records and Explainer configuration/prompt version. Every cache, history and job read reauthorizes. UI labels distinguish record lookup, fresh generation, cache, fallback and retrieval abstention. No private chat is added to the shared review export.

## Endpoints

- `POST /api/v1/contracts/{id}/chat/jobs`: CSRF-protected question, exact version and idempotency UUID; returns a durable job, including already-completed deterministic/cache answers.
- `GET /api/v1/contracts/{id}/chat/history?version_id=...`: only the caller's accessible version history.
- Existing job detail, events, cancellation and resumption endpoints enforce chat ownership and current source access.

## Verification checkpoint

The initial eight focused checks passed in 74.24 seconds and covered schema drift, private history, cache isolation, access revocation during generation, cancellation, retry, invalid citations and audit scheduling. The chat tests use scripted provider and index outputs. The production frontend passed strict TypeScript checking and Vite compilation. [Build output](phase06_evidence/frontend-build.txt)

The first full host regression run passed 88 of 89 checks. Under concurrent browser/model load the restart fixture reclaimed an interrupted audit but left it running. The same test passed separately in 59.65 seconds. Inspection showed that a claim previously renewed only the job lease, leaving the worker's earlier expiry in effect. Claims now renew both leases atomically, and the serialization test checks their timestamps. [First suite](phase06_evidence/backend-initial.txt) · [Isolated recovery check](phase06_evidence/worker-recovery-retest.txt)

With synchronized leases, the second full run passed 88 of 89 checks, including all nine chat tests. The worker restart fixture hit its old startup deadline before claiming its first job. The final fixture waits for each Python subprocess to finish loading, then enforces the existing checkpoint and recovery deadlines. Its assertions still require an actual process kill, a second worker, persisted audit progress, one auditor run and completed coverage. The final recovery and claim-serialization tests passed together in 55.35 seconds. This gives passing observations for all 89 cases across runs. [Second full suite](phase06_evidence/backend-tests.txt) · [Final focused checks](phase06_evidence/recovery-final.txt)

The first Edge run took 325.292 seconds of browser interaction. Qwen extracted the policy, Groq 120B audited the contract, Gemma reviewed it, Groq 20B proposed the repair and local Llama 8B explained the approved deadline. Two distinct accounts approved version 2. The 30-minute answer cited both the contract and the policy. The browser opened a citation, showed a cache hit and downloaded the approved DOCX. [First browser record](phase06_evidence/initial-browser-evidence.json)

The initial test accepted an earlier operational-evidence warning while the cancellation-fee request was still running. The corrected assertion captures the fee submission's job ID and requires its completed Llama answer in both the browser and saved history.

The corrected browser run took 633.938 seconds of interaction. It created the agreement, indexed both uploads, found the 60/30-minute conflict, adopted a revision, re-audited version 2 and recorded approval from both parties. The database contains nine valid runs across five distinct model IDs and one interrupted extractor attempt. The resumed extractor completed successfully. The approved DOCX downloaded, the partner saw an empty private history, and revoking the owner blocked history, job, citation and cached submission access. [Browser record](phase06_evidence/browser-evidence.json) · [Model trace](phase06_evidence/verified-model-trace.json)

The fresh deadline answer took 91.97 seconds and cited “within 30 minutes of a breakdown” in both the revised contract and the policy. Its cache hit referenced the original model run. For job `ab1fa328-5ff4-4601-bc04-5b81331f86c3`, local Llama took 75.10 seconds and answered “The evidence does not specify a cancellation fee.” Its saved result had `insufficient=true` and zero quotes. The separate late-bus question requested trip or service records directly. Both captured layouts show these distinct answers, and the 390-pixel browser viewport had no horizontal overflow. These two observed generation times leave the general performance target open. [Desktop capture](phase06_evidence/chat-desktop.png) · [Mobile capture](phase06_evidence/chat-mobile.png)

The normal SQLite database advanced from `0005_reviews` to `0006_chat` after a verified backup. All 37 application table counts matched, including 11 users and 9 contracts. SQLite integrity and foreign-key checks passed. [Migration record](phase06_evidence/normal-migration.json)

## Reproduce the browser check

With the local models installed, Ollama running and the operator's Groq Free configuration available, run the following from the repository in PowerShell. Each run creates fictional records in a fresh ignored runtime. The browser explicitly grants consent for its fictional organizations, parties and documents. The backend suite can run independently with `.\.venv-v3\Scripts\python.exe -m pytest backend/tests -q`.

```powershell
.\.venv-v3\Scripts\python.exe scripts/prepare_phase06_smoke.py
Push-Location frontend
$env:PG_E2E_PHASE06='true'
try { node ./node_modules/playwright/cli.js test } finally {
    Remove-Item Env:PG_E2E_PHASE06
    Pop-Location
}
.\.venv-v3\Scripts\python.exe scripts/verify_phase06_evidence.py
```

For a manual check, start `.\scripts\dev_v3.ps1 -Development`, open a contract with indexed sources, select an audited version and ask about a clause. Open its citation and repeat the same question to check the cache label. Switch to another version and confirm its history and status.
