# Phase 00 diagnostics and fictional pilot

Run from the existing repository in Windows PowerShell. These tools are separate from the preserved application and the now-verified [Phase 01 foundation](PHASE_01_FOUNDATION.md). They send only the bundled fictional bus fixture. No source document uploads, database changes, account upgrades or provider substitutions occur.

## Environment

The inspected environment uses Python 3.13.3 and `venv`. Phase 00 direct dependencies are pinned in `requirements-phase00.txt`. Install only if they are missing; the existing environment already contains these versions. This is not a lockfile for the future application. Alembic, the React scaffold and their clean-install verification belong to Phase 01. Legacy `requirements.txt` remains unchanged.

```powershell
Set-Location 'C:\Users\hafiz\OneDrive\Desktop\gen ai\compliance-audit-agent'
# Optional in a fresh environment only:
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-phase00.txt

.\venv\Scripts\python.exe scripts/doctor.py
# Equivalent PowerShell wrapper:
.\scripts\doctor.ps1
```

Doctor prints selected hardware facts, package/runtime versions, installed model tags/digests and cloud blockers. It reads only allowlisted configuration; it prints key presence, never the key. A failed CIM query or different host is explicitly target-unverified. Run it on the T480s to establish target results. Graphics inventory alone does not establish acceleration; inspect each pilot's `loaded_models[].size_vram`. Disk/RAM figures are snapshots and will change.

## Local models and sequential pilots

First inspect free space using doctor. Ollama normally stores models under `%USERPROFILE%\.ollama\models`; an `OLLAMA_MODELS` override or a separately configured service may use a different volume. Check that volume before a pull. The initial three candidates total approximately 6.6 GB of published download sizes. Temporary download files and runtime allocations need extra capacity. RAM includes model weights, context/KV cache and runtime overhead; a download fitting on disk does not prove it fits available RAM.

Run each command to completion before the next. Existing weights are preserved. Repeating a pull resumes/reuses available blobs. Do not run other inference applications during a pilot. The pilot refuses a cold run when another model is loaded; it never evicts a pre-existing user model.

```powershell
ollama pull qwen2.5:3b
.\venv\Scripts\python.exe scripts/pilot.py --role extractor
ollama pull gemma3:4b
.\venv\Scripts\python.exe scripts/pilot.py --role critic
ollama pull llama3.2:1b
.\venv\Scripts\python.exe scripts/pilot.py --role explainer
```

Equivalent wrapper: `.\scripts\pilot.ps1 -Role extractor`. Every invocation writes a new JSON under `logs/v3-phase00/`. Exit 0 means all four attempts passed the fixture checks; exit 2 means blocked/failed. An explicit `--output` refuses existing files. Working logs are gitignored; selected synthetic traces are copied to `docs/pilot_evidence/` alongside the reviewed report. Installed candidate licenses returned by `/api/show` are preserved in `docs/model_licenses/` with hashes in results.

Cold means **no model loaded in Ollama**, not a reboot or flushed OS disk cache. Warm requires the exact installed digest still loaded. Each successful request records actual model ID, wall time, available provider load/prompt/decode timings, token counts, finish reason and output validation. Local generation is serialized by a process lock, uses four CPU threads, bounded context/output budgets, a 120-second request deadline and no retries. The pilot requests unloading only its own loaded model afterward. A timed-out HTTP request does not prove server-side generation was cancelled; check `ollama ps` before rerunning. Automatic retries stop after a request failure; validation failures remain visible across all four attempts.

The checker validates schemas, exact source IDs and simple expected fixture facts. It does not measure general extraction accuracy, legal correctness, full source coverage or final performance percentiles. The critic receives the original sources and deliberately incorrect proposed finding. The repair writer receives a recorded fictional decision; generated text is only a proposal.

For separate offline candidate tests (approximately 3.7 GB extra; recheck disk first):

```powershell
ollama pull phi3:mini
.\venv\Scripts\python.exe scripts/pilot.py --role auditor --profile offline
ollama pull granite3.3:2b
.\venv\Scripts\python.exe scripts/pilot.py --role repair_writer --profile offline
```

These tests alone do not establish the full disconnected lifecycle required in Phase 07.

### Explicit Llama 3B comparison

```powershell
.\venv\Scripts\python.exe scripts/pilot.py --role explainer --candidate-model llama3.2:3b --explainer-suite
```

This tests the already-installed candidate without changing `config/models.yaml`. The candidate override is limited to the local explainer. The optional suite adds five frozen, differently prompted single-request development cases after the unchanged four baseline requests. Nine sequential calls are made; each keeps the existing context/output/time limits and no automatic retry. Source-based review is required because numeric/citation screening can miss contradictions. The 29 October result is **not approved**: baseline 0/4 accepted, plus substantive errors in two additional cases. See [Llama 3B verification](LLAMA_3B_VERIFICATION.md); original 1B and 3B traces are preserved.

## Optional Groq Free pilot

Leave cloud disabled to use local diagnostics/pilots. To enable a pilot, edit the existing local `.env` without overwriting its other values, or set fixture permissions only in the pilot process environment. Use `.env.example` as a reference; never put a real key in that example, in source control or in chat. Confirm the account's Free plan in the Groq console. Neither the operator flag nor a model catalog independently verifies billing status. Do not upgrade the account. On 29 October the user confirmed Free and both live role pilots passed; see [Groq verification](GROQ_VERIFICATION.md). Fixture permissions were temporary, so ordinary cloud defaults remain disabled.

Set the backend-only `GROQ_API_KEY` locally and explicitly set all of these fictional-pilot permissions to `true`: `PG_CLOUD_ENABLED`, `GROQ_FREE_PLAN_CONFIRMED`, `PG_PILOT_CLOUD_ALLOWED`, `PG_ORG_A_CLOUD_ALLOWED`, `PG_ORG_B_CLOUD_ALLOWED`, `PG_CONTRACT_CLOUD_ALLOWED`, `PG_DOCUMENT_CLOUD_ALLOWED`. Leave `PG_OFFLINE=false`. Any missing/false flag blocks **both catalog and inference requests**. These fixture flags are not a replacement for future database-backed application authorization. Environment variables override `.env`.

```powershell
.\venv\Scripts\python.exe scripts/pilot.py --role auditor
.\venv\Scripts\python.exe scripts/pilot.py --role repair_writer
```

Only the two allowlisted Groq model IDs are permitted. After passing every gate, the pilot records available catalog IDs and makes four bounded generation requests, spaced at least ten seconds apart. It stops on HTTP/network errors (including 429) without automatic retry or fallback. Only numeric Retry-After is recorded. Cloud runs are first/repeat requests: cloud cold/warm server state and load timing cannot be controlled or inferred. Keys, response headers, error bodies and reasoning fields are excluded from artifacts.

## Verification

```powershell
.\venv\Scripts\python.exe -m pytest tests/test_phase00.py -q
.\venv\Scripts\python.exe -m pip check
```

Manual check: run doctor, then one installed role; open its emitted JSON and confirm the requested/actual model, installed digest, source IDs and four individual results. With default configuration, the auditor command must instead show blocked with zero runs. A catalog listing, model download or mocked test never counts as successful generation.

Official API references: [Ollama chat/schema/timing](https://docs.ollama.com/api/chat), [Groq structured output](https://console.groq.com/docs/structured-outputs), [rate limits](https://console.groq.com/docs/rate-limits), [billing plans](https://console.groq.com/docs/billing-faqs). See [model inventory and license links](MODEL_INVENTORY.md).
