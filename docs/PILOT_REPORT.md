# PolicyGuard v3 — Phase 00 feasibility pilot

**5 November follow-up:** Development feasibility is verified: Llama 8B passed the extractive suite and remains the configured explainer, with latency above target. Phi and revised Granite each passed four actual local calls; the original title-only Granite failures remain preserved. A real Qwen/Phi/Gemma local application audit passed. The three-window hybrid audit and Phase 05 revision/re-audit/two-party approval browser journey also passed. See [prerequisite evidence](PENDING_BLOCKERS.md), [offline results](OFFLINE_VERIFICATION.md) and [Phase 05](PHASE_05_REVIEWS.md). The dated blocked baseline below is historical, not current readiness.

Updated 29 October 2026, Asia/Karachi. **Phase 00 verification remains blocked by Llama quality and incomplete offline checks. Release NOT READY.** Qwen's revised extractor and Gemma critic passed this fixture; Llama's main answer remained incomplete after one prompt revision. **Groq access is now verified: both approved models passed four actual requests each** after the user supplied the key and confirmed Free. See [Groq verification](GROQ_VERIFICATION.md). Phase 01 foundation is separately verified; older host/environment paragraphs below describe the 23–27 October baseline.

## Host and repository

The diagnostic ran on the actual **Lenovo ThinkPad T480s**, product 20L7CTO1WW: Intel Core i7-8550U, 4 cores/8 logical processors, 17,027,801,088 bytes installed RAM (15.86 GiB), Windows 11 Pro 10.0.26200, Intel UHD Graphics 620. At the 23 October 09:30 UTC inventory, available RAM was 6,435,995,648 bytes (5.99 GiB), C: free space 24,091,090,944 bytes (22.44 GiB), E: free 21,337,141,248 bytes (19.87 GiB). These are snapshots, not available-memory guarantees or peak measurements.

Python 3.13.3, Node 22.19.0 and npm 10.9.3 are installed. Ollama reported 0.40.7 on 22 October and 0.40.8 on resumption, 23 and 27 October; this task did not upgrade it. All real inference below used 0.40.8. Ollama reported zero VRAM allocation for the measured candidates, consistent with CPU execution; integrated graphics inventory alone was not counted as acceleration. On 27 October before the critic pilot, available RAM was 4,630,646,784 bytes and C: free space was 22,120,247,296 bytes (`doctor-oct27.json`).

Repository: `compliance-audit-agent`, remote `Bilal191919/langgraph-compliance-audit-agent`, existing branch `codex/development-2026-10-09`. Prior tracked/untracked edits, databases, documents and existing model weights are preserved. No reset, stash, commit, push or deployment. Existing FastAPI, Streamlit, LangGraph, RAG/evidence/versioning and unfinished audit modules are reuse candidates. React, v3 auth, SQLAlchemy/Alembic application migrations, durable worker and Groq application router remain future-phase work.

Installed versions include FastAPI 0.139.0, Pydantic 2.13.4, SQLAlchemy 2.0.51, LangGraph 1.2.6, checkpoint-sqlite 3.1.0, Chroma 1.5.9, sentence-transformers 5.6.0, torch 2.12.1, PyPDF2 3.0.1 and python-docx 1.2.0. Alembic and pypdf are absent. The legacy requirements use lower bounds, not a reproducible lock. `requirements-phase00.txt` pins only the five tested pilot dependencies; final application/frontend locks and clean-install validation remain Phase 01 work.

## Method and trace interpretation

Each local experiment is one model-unloaded cold request plus three warm requests with its installed digest still loaded, temperature 0, four threads and a 120-second request deadline. Cold does not mean OS-cache-cold or rebooted. Qwen and Gemma context/output budgets are 4096/384 tokens; Llama uses 2048/128. No parallel local generation or automatic model substitution. Qwen v2 overlapped Gemma's weight download; the Gemma pilot overlapped Llama's download. Normal desktop processes remained active: these are preliminary feasibility observations, not controlled hardware benchmarks or cross-model speed comparisons on an identical task.

P1 is a fictional school policy requiring replacement-bus arrival within 30 minutes; C1 is a fictional contract allowing supply within 60 minutes. Only repair-writing receives D1, an explicit fictional human decision to change the contract deadline to 30 minutes. The critic independently receives both sources and an intentionally wrong proposed `aligned` finding. Schema validation, exact source IDs and simple fixture facts are checked separately from network success. No legal-accuracy or general dataset-accuracy claim is made.

Nanosecond Ollama fields are converted to seconds. Wall time includes client/transport overhead. Provider load, prompt evaluation and decoding are separate. A 200 response can still fail quality. Actual model ID must match the requested candidate. No secret, response reasoning field or private user document is persisted. Configuration readiness stays `unverified`; model count is based on actual successful calls, never role names, downloaded weights or mocked tests.

## Qwen extractor: original prompt failure

Installed model `qwen2.5:3b`, Q4_K_M, 1,929,912,432 bytes on disk. Digest:

`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`

Prompt `bus-v1` returned only C1/60 minutes in **all four requests**, omitting P1. Structured JSON alone was insufficient. Each failed the source completeness and deadline checks. Original failures remain in `logs/v3-phase00/hybrid-extractor.json`. Its extractor instruction was: `Extract both deadlines with their source IDs; exclude D1 from obligations.` All other message construction and schema fields match the current pilot; the input SHA-256 identifies the original request messages.

| Run | Wall s | Load s | Prompt s | Decode s | Output tokens | Fixture result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Cold | 27.6532 | 9.9832 | 6.5799 | 9.9394 | 87 | fail: omitted P1 |
| Warm 1 | 9.9131 | 0.0137 | 0.1139 | 8.6582 | 80 | fail: omitted P1 |
| Warm 2 | 9.5755 | 0.0081 | 0.1128 | 8.5112 | 80 | fail: omitted P1 |
| Warm 3 | 10.3731 | 0.0093 | 0.1280 | 9.0003 | 80 | fail: omitted P1 |

## Qwen extractor: revised development prompt

`bus-v2` explicitly asks for each source, including policy requirements and contract obligations, with one obligation per source. It removes the instruction about excluding D1, which was not in the extractor's input. Same model and budgets, new trace `logs/v3-phase00/hybrid-extractor-v2.json`; all four outputs contained P1/30 and C1/60 with a short grounded explanation. This is a development correction on the same fixture, not independent held-out evaluation.

| Run | Wall s | Load s | Prompt s | Decode s | Output tokens | Fixture result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Cold | 34.4989 | 7.1648 | 8.0736 | 18.0492 | 122 | pass |
| Warm 1 | 25.7933 | 0.0184 | 0.1715 | 24.3912 | 122 | pass |
| Warm 2 | 19.9505 | 0.0150 | 0.2024 | 17.8548 | 122 | pass |
| Warm 3 | 17.2366 | 0.0227 | 0.1709 | 15.6777 | 122 | pass |

Ollama loaded-model size was 2,168,371,280 bytes with `size_vram=0` in each Qwen run. This is not whole-process peak RAM. Short fixture extraction takes tens of seconds on this laptop; it supports queued work, not a claim of instant full-document audits. Full source-coverage enforcement is necessary because the original omission was repeatable.

## Gemma critic — 27 October

Installed `gemma3:4b`, Q4_K_M, 3,350,272,403 bytes on disk including its projector. Digest:

`68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7`

All four real requests independently classified the sources as `conflicting`, marked the deliberately incorrect `aligned` proposal `challenged`, cited P1 and C1 and explained the 30/60-minute discrepancy. This establishes the small independent-critic fixture, not general critic accuracy. Trace: `logs/v3-phase00/hybrid-critic.json`.

| Run | Wall s | Load s | Prompt s | Decode s | Output tokens | Fixture result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Cold | 29.8842 | 8.9862 | 9.9917 | 10.3981 | 64 | pass |
| Warm 1 | 12.2040 | 0.0125 | 0.6038 | 10.8323 | 64 | pass |
| Warm 2 | 13.2554 | 0.0139 | 0.6739 | 11.7555 | 64 | pass |
| Warm 3 | 11.6169 | 0.0091 | 0.5640 | 10.3608 | 64 | pass |

Ollama reported loaded size 2,888,784,936 bytes, zero VRAM and context length 4096. The text-only request does not establish vision performance or full model/process peak RAM. The preserved Gemma license hash is `dd084c7d92a3c1c14cc09ae77153b903fd2024b64a100a0cc8ec9316063d2dbc`.

## Llama explainer — 27 October

Installed `llama3.2:1b`, Q8_0, 1,321,098,329 bytes on disk. Digest:

`baf6a787fdffd633537aa2eb51cfd54cb93ff08e28040095462bb63daf552878`

Original `bus-v1` instruction: `Briefly explain the difference in deadlines in P1 and C1. Cite both; do not invent actual service performance.` All four requests omitted P1/30 minutes and returned an empty source-ID list; all were rejected despite valid JSON. Trace: `logs/v3-phase00/hybrid-explainer.json`.

| Run | Wall s | Load s | Prompt s | Decode s | Output tokens | Fixture result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Cold | 19.2926 | 5.2019 | 5.8167 | 7.0487 | 62 | fail: missing P1 and citations |
| Warm 1 | 8.1875 | 0.0196 | 0.1644 | 6.7496 | 62 | fail: missing P1 and citations |
| Warm 2 | 8.9122 | 0.0264 | 0.1751 | 6.4079 | 62 | fail: missing P1 and citations |
| Warm 3 | 6.7832 | 0.0120 | 0.1667 | 5.6545 | 62 | fail: missing P1 and citations |

Ollama reported loaded size 1,454,291,025 bytes and zero VRAM. Preserved Llama license/acceptable-use notice hash: `6de58700b9be15ef328dc638041e16c5aee6c576ba971b64200ccacfc0a60b5f`.

Revised `bus-v2` explicitly asks for both source deadlines in one comparison sentence and both IDs in `source_ids`. Same model and budgets; trace `hybrid-explainer-v2.json`. All four responses now included correct P1/C1 IDs and explained both deadlines in the `explanation` field, but the main `answer` still contained only C1/60 minutes. The main-answer comparison check therefore **failed all four runs**. This is a field-completeness failure, not a claim that the model omitted the policy from its entire JSON response. No token truncation was observed; raising the output cap would not address this particular failure. The original failures remain unchanged.

| Run | Wall s | Load s | Prompt s | Decode s | Output tokens | Fixture result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Cold | 19.0402 | 3.2598 | 6.1539 | 8.6564 | 82 | fail: incomplete main answer |
| Warm 1 | 9.7601 | 0.0146 | 0.1692 | 8.5444 | 82 | fail: incomplete main answer |
| Warm 2 | 9.0547 | 0.0151 | 0.1627 | 7.8212 | 82 | fail: incomplete main answer |
| Warm 3 | 8.8478 | 0.0124 | 0.1535 | 7.7673 | 82 | fail: incomplete main answer |

**29 October replacement comparison completed; not approved.** Already-installed `llama3.2:3b` was tested using the unchanged `bus-v2` input hash/budgets: one cold plus three warm requests, all failing the self-contained main-answer gate. Five additional development examples exposed a false unit claim and an internally contradictory hotel answer. The runner, original trace, corrected checker false negative and separate source review are detailed in [Llama 3B verification](LLAMA_3B_VERIFICATION.md). Cold baseline took 31.135 seconds; warm baseline 9.0043–10.0268 seconds. No mapping changed. A different output schema/prompt requires a new recorded experiment, without weakening evidence checks.

## Actual model counts

Through 27 October there were 20 real local generation responses from three IDs: eight accepted, twelve failed. Groq added eight accepted responses from two more IDs. The subsequent Llama 3B comparison added four failed same-prompt baseline responses and five differently prompted development screens. **Combined: 37 responses from six IDs. The 32 original baseline-pilot responses include 16 accepted outputs from four IDs; the five extra development screens are reported separately.** Their original numeric/citation checker passed four, while source review found three basically acceptable comparisons. These are not general accuracy estimates or five approved models. Offline fallback candidates produced zero responses; full lifecycle remains unverified.

## Other candidate status

| Candidate | Actual result |
| --- | --- |
| `gemma3:4b` | Installed; one cold and three warm real critic requests passed |
| `llama3.2:1b` | Installed; baseline and revised experiments both failed the main-answer quality gate; revised citations/explanation were correct |
| Candidate `llama3.2:3b` | Explicitly tested 29 October without mapping changes; same-prompt baseline 0/4 accepted and additional factual errors; replacement not approved |
| Groq `openai/gpt-oss-120b` | 29 October: authenticated catalog access and 4/4 real auditor responses passed; exact model, conflict and citations checked |
| Groq `openai/gpt-oss-20b` | 29 October: authenticated catalog access and 4/4 real repair responses passed; proposed 30-minute clause and citations checked |
| Offline `phi3:mini`, `granite3.3:2b` | Not installed; separate explicit pull/test commands supplied; offline lifecycle unverified |

Public official pages and actual authenticated catalog access were checked. Cloud pilot checks all gates before even the catalog request, uses allowlisted models, limits a run to four requests spaced ten seconds apart, and stops on errors/429 without paid fallback. Cloud first/repeat requests cannot be represented as controlled cold/warm server measurements. User-confirmed Free status is recorded, not inferred from an API response; permanent business-cloud permissions remain disabled.

No replacement has been applied. Keep Qwen provisionally with explicit source-level extraction and deterministic coverage checks. If broader development cases continue omitting requirements, compare a stronger extractor under the same evidence checks and laptop budgets before proposing a mapping change. Existing `qwen2.5:0.5b`, `llama3.2:3b`, `llama3.1:8b` and `gemma4:latest` are not counted as substitutes. Missing Groq access can be investigated with the specified offline candidates; that is not yet a tested replacement or successful five-model lifecycle.

## Evidence, licenses and remaining gates

- Diagnostics: `logs/v3-phase00/doctor.json` (22 October), `doctor-resume.json` (23 October).
- Final measured inventory, 27 October: `doctor-final.json` records seven installed tags (four preserved originals plus three new candidates), Ollama 0.40.8, **zero loaded models after pilot cleanup**, no configured Groq key and 22,145,466,368 bytes free on C:. Raw-count verification confirmed 20 responses, eight accepted outputs, three responding IDs and two accepted IDs. Documentation was finalized on 29 October; these measurements were not rerun or relabeled with that date.
- PowerShell wrappers verified: `doctor.ps1` produced `doctor-wrapper.json` and reported the local T480s/reachable Ollama; `pilot.ps1 -Role auditor` produced the expected blocked trace `hybrid-auditor-cd715955.json` with no cloud request.
- Downloads: `logs/v3-phase00/pull-qwen.txt`, `pull-gemma.txt`, `pull-llama.txt`; all three sequential pulls completed and verified their digests. Storage was inspected first; existing weights were preserved. Gemma's fluctuating transfer progress was a download issue, not an inference-speed result.
- Cloud blocked traces: `hybrid-auditor.json`, `hybrid-repair-writer.json` in the same log folder.
- Final focused fault/validation tests after the Llama prompt change: **30 passed in 0.81 seconds**, `logs/v3-phase00/tests-oct27.txt`. These include mocked cloud redaction/429 handling, fail-closed permissions, source validation, missing/busy models, context budgets, deadlines and process locking. They are separate from real model traces. Earlier runs remain in `tests.txt` (27 passed) and `tests-final.txt` (30 passed).
- Existing regression selection: 59 passed in 71.71 seconds (`tests/test_evidence_foundation.py`, `tests/test_structured_audit.py`, `tests/test_audit_interfaces.py`). Two existing deprecation warnings concerned Starlette/httpx and PyPDF2. `pip check`: no broken requirements.
- Local Qwen license preserved from `/api/show`; SHA-256 `b5c0e5cf74cf51af1ecbc4af597cfcd13fd9925611838884a681070838a14a50`. The 3B variant uses the Qwen Research License, not a blanket Apache claim. See [candidate sources and notices](MODEL_INVENTORY.md).

Working logs are gitignored. Selected completed synthetic traces and the target inventory are also preserved in [pilot_evidence/](pilot_evidence/) for review alongside these tables; they contain no real business documents or keys. The 29 October auditor/repair traces and refreshed inventory are linked in [Groq verification](GROQ_VERIFICATION.md). No p95, final latency-target pass, peak RAM, complete five-model application lifecycle, full offline lifecycle or general accuracy has been established. Use [Phase 00 setup and exact commands](PHASE_00_SETUP.md) to reproduce diagnostics, pilots and tests. Phase 01 is verified; later phases require the user's next instruction.
