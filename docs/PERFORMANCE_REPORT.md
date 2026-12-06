# Phase 07 performance on the target laptop

Updated 13 November 2026. The target is a Lenovo ThinkPad T480, model 20L7CTO1WW, Intel i7-8550U (4 cores / 8 threads) and 17.0 GB installed RAM, running Windows 11. Ollama 0.40.14, Python 3.13.3, FastAPI 0.139.0, LangGraph 1.2.6, ChromaDB 1.5.9 and ONNX Runtime 1.27.0 were used. Local model digests are in each raw `report.json`.

## Offline profile — clean retry completed

Final raw measurements: [`offline-8d8d3e81/report.json`](../logs/v3-phase07/offline-8d8d3e81/report.json), [`worker.log`](../logs/v3-phase07/offline-8d8d3e81/worker.log), [`memory.csv`](../logs/v3-phase07/offline-8d8d3e81/memory.csv), and [`network.jsonl`](../logs/v3-phase07/offline-8d8d3e81/network.jsonl). The clean retry completed with 25 lookups, 5/5 cold and 20/20 warm valid cited answers, a cache repeat and adversarial-question abstention. The first run is preserved at [`offline-bee01688/report.json`](../logs/v3-phase07/offline-bee01688/report.json); that attempt completed five cold and 17 warm answers before its eighteenth warm request exceeded the 720-second observation window during a worker interruption/retry. The retry did not reproduce the timeout.

| Observation | Samples | p95 or result | Target | Outcome |
| --- | ---: | ---: | ---: | --- |
| Authorized database lookup | 25 | 0.130 s | ≤1 s | met |
| Queue acknowledgement, cold chat | 5 | 0.110 s | ≤1 s | met |
| Queue acknowledgement, warm chat | 20 | 0.118 s | ≤1 s | met |
| Cited, validated cold answer | 5/5 valid | 78.58 s | ≤15 s | missed |
| Cited, validated warm answer | 20/20 valid | 37.46 s | ≤15 s | missed |
| First raw Ollama token, warm | 20 | 1.91 s | ≤3 s first useful text | raw token met; validated useful UI text takes 37.46 s p95 |
| Local extraction/audit/Critic benchmark | 1 | 339.53 s; waiting for review; includes one 63.74 s chat yield | ≤300 s | total wall time missed |
| Chat submitted during audit | 1 | 63.74 s | — | completed with citations |
| Cached repeat | 1 | 0.110 s | — | cache hit |
| Adversarial absent-fee question | 1 | completed with `insufficient=true`; unsupported fee not repeated | — | passed |

Nearest-rank p95 uses `sorted[ceil(0.95 × n) - 1]` with zero-based indexing. For 20 samples, p95 is the 19th sorted value; for five samples it is the maximum. The offline benchmark audit intentionally yielded to one chat, so its 339.53-second wall time includes that wait. The two separate uninterrupted local browser audits took 259.54 and 338.14 seconds; one met and one missed the five-minute target. These are two observations, not a stable latency distribution.

During the clean run, peak summed Ollama service/runner working set was about 9.50 GB; peak Python client and worker working sets were about 108 MB and 321 MB. Across warm chat windows, peaks were about 5.63 GB, 108 MB and 321 MB. These are Windows process working sets, not unique resident physical memory; shared pages may be double-counted. Ollama reported zero VRAM for cited model calls. The Llama 3.1 8B Q4_K_M weight file is about 4.92 GB.

The fixture used two fictional source documents (13 and 15 words) and the same deadline question for each cold and warm generation. Each answer had to be fresh, cite permitted sources, include the 30-minute deadline and fit within the configured 128-token budget. The model returned correct cited answers for every completed sample. This bounded fixture does not establish general accuracy.

## Hybrid profile — measured

Raw measurements: [`hybrid-d246ae31/report.json`](../logs/v3-phase07/hybrid-d246ae31/report.json), [`worker.log`](../logs/v3-phase07/hybrid-d246ae31/worker.log), and [`memory.csv`](../logs/v3-phase07/hybrid-d246ae31/memory.csv). The run exited successfully with all 25 lookups, 5/5 cold and 20/20 warm cited answers, cache and adversarial-question checks.

| Observation | Samples | p95 or result | Target | Outcome |
| --- | ---: | ---: | ---: | --- |
| Authorized database lookup | 25 | 0.133 s | ≤1 s | met |
| Queue acknowledgement, cold chat | 5 | 0.276 s | ≤1 s | met |
| Queue acknowledgement, warm chat | 20 | 0.119 s | ≤1 s | met |
| Cited, validated cold answer | 5/5 valid | 83.94 s | ≤15 s | missed |
| Cited, validated warm answer | 20/20 valid | 36.36 s | ≤15 s | missed |
| First raw Ollama token, warm | 20 | 1.91 s | ≤3 s first useful text | raw token met; validated useful UI text takes 36.36 s p95 |
| Initial hybrid extraction/audit/Critic | 1 | 216.19 s; waiting for review | ≤300 s | met for this fixture |
| Chat submitted during audit | 1 | 126.07 s | — | completed with citations |
| Cached repeat | 1 | 0.114 s | — | cache hit |
| Adversarial absent-fee question | 1 | completed with `insufficient=true`; unsupported fee not repeated | — | passed |

The hybrid run had no invalid or missing cold/warm answer. Peak total Ollama service/runner working set was 9.02 GB; peak client and worker working sets were 109 MB and 323 MB. Warm-window peaks were 5.63 GB, 109 MB and 323 MB. The audit used local Qwen 2.5 3B, Groq Free GPT-OSS 120B and local Gemma 3 4B. The Groq key is excluded from reports and logs. No paid fallback was used.

## Lifecycle and offline boundary

The independent Edge journey passed end to end against a fresh offline fixture: local Qwen extraction, Phi audit, Gemma critique, Granite revision, Llama cited chat, two-party approval, DOCX export, abstention on a missing fee, citation opening, and account/revocation isolation. Its saved evidence and model trace are in [`phase07_evidence/`](phase07_evidence/). Python egress guards covered API, worker and parser processes; Edge external DNS/networking was restricted. The benchmark guard registered four Python processes with zero denied external attempts; the browser journey guard registered five with zero denied attempts. The host's existing Ollama daemon/native libraries are outside the Python hook, and physical network interfaces were **not** disconnected. System-wide disconnected operation is therefore not verified.

The timed-out offline run was retried from a fresh fictional database and the full benchmark then passed its answer, cache and injection checks. A separate attempt to resume its old job from the default sandbox could not reach Ollama because that sandbox denies localhost sockets; it was stopped and does not count as a recovery test. The original timeout report remains preserved.

## Reproduce

From the repository root with Ollama and local weights available, run profiles separately. The hybrid profile also uses the configured Groq Free key and synthetic consent. Each command creates a new fictional database under ignored `logs/v3-phase07/`.

```powershell
.\.venv-v3\Scripts\python.exe scripts/benchmark_phase07.py --profile offline
.\.venv-v3\Scripts\python.exe scripts/benchmark_phase07.py --profile hybrid
.\.venv-v3\Scripts\python.exe scripts/verify_phase07_source_scope.py
```

Each report saves incrementally. The application and a separate real worker serve production FastAPI endpoints in an isolated fixture; browser/render transport is excluded. The harness measures 25 direct lookup timings, one chat submitted during an active audit, five cold and twenty warm identical cited chats. It expires cache entries only inside its disposable database. `/api/ps` confirms whether Llama is resident before submission. A completed answer must pass model, citation, fact and token-budget checks. Queue wait is job creation to its first persisted claim; queue acknowledgement is the submission response time. Windows working sets are sampled once per second.

For the browser offline lifecycle and its verifier, see [the offline runbook](OFFLINE_RUNBOOK.md). The cited-answer target and whole-machine disconnection gates remain open. The completed 30-scenario evaluation has separate accuracy and timing results. [Evaluation report](EVALUATION_REPORT.md)
