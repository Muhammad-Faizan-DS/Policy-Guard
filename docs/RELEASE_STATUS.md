# Release decision: NOT READY

Updated 24 November 2026. The local academic prototype runs from an extracted source distribution on Windows. A19's fictional comparison is complete. A17 and A18 still prevent final release acceptance.

## Open release gates

| Gate | Current finding | Needed to close |
| --- | --- | --- |
| A17 performance | Warm cited-answer p95 was 36.36 seconds hybrid and 37.46 seconds offline against a 15-second target. An uninterrupted offline audit took 338.14 seconds against a 300-second target. | Demonstrate the required timings on the target laptop under the benchmark protocol. |
| A18 whole-host offline | Complete offline browser lifecycle passed with process/Edge restrictions and zero recorded external attempts. Host Ollama/native code was outside the Python guard; physical Wi-Fi/Ethernet disconnect was not performed. | Repeat the lifecycle with the host's external network interfaces disconnected while loopback stays available. |
| A20 final acceptance | Source installation, model lifecycle evidence and evaluation are available. The performance and whole-host offline gates remain open. | Close A17 and A18 and record the resulting acceptance evidence. |

## Semester handoff verification

| Check | Observed result on 24 November |
| --- | --- |
| Fresh installation and startup | Installed the backend lock in a new Python 3.13 environment. `pip check` found no broken requirements. Clean `npm ci`, strict TypeScript checking and Vite production build passed. The extracted copy's documented PowerShell launcher brought up the database, worker, API and frontend, then stopped its owned processes. |
| Local data setup | Used a new database and ran the documented migration and demo seed twice. The second upgrade created a SQLite backup. Installed MiniLM in the extracted copy from the pinned, locally cached archive using its checksum-verifying setup command. |
| Backend tests | Full suite at collection time passed 92/92 in 964.98 seconds. Two additional evaluation checkpoint and selection regression tests passed separately. |
| Account and document flow | Two real Edge tests passed from the extracted copy in 114.30 seconds, including immutable uploads, retrieval, citation access and partner privacy. Four seeded sessions also verified that both parties see the same two distinct bus agreements, the hotel sees its cleaning agreement and an unrelated account receives HTTP 404 for the bus ID. |
| Hybrid lifecycle | In the clean copy the school and transport company each supplied a policy for the same draft. Edge surfaced the 30/60-minute conflict, exercised revision and re-audit, recorded both approvals, checked cited chat and exported the approved version with both policies. The browser journey took 682.91 seconds. Four rejected model attempts and 14 valid runs across five distinct IDs are preserved in the [hybrid trace](phase08_evidence/hybrid-lifecycle.json). |
| Offline lifecycle | In the clean copy Edge exercised the one-policy audit, revision, re-audit, approvals, chat and export in 667.00 seconds. The verifier confirmed nine valid runs across five local IDs. Three invalid audit attempts were retained. Five guarded Python processes recorded zero external attempts. Physical networking stayed connected. [Offline trace](phase08_evidence/offline-lifecycle.json) |
| Process restart | In the extracted copy the test killed its worker after step 2. The replacement completed all 12 persisted steps and produced one completion event. SSE reconnection lost and duplicated zero events. |
| Frozen comparison | All 90 case/variant combinations have scores. Of 18 held-out cases, 17 passed every validator and one returned a rejected no-Critic answer. The held-out Auditor matched 15/17 finding labels. No held-out case required a revision. [Evaluation and raw synthetic responses](EVALUATION_REPORT.md) |
| Source distribution | `scripts/package_v3_source.py` builds `logs/v3-phase08/handoff/PolicyGuard-v3-source.zip` from text sources, documentation, pinned dependency manifests and fictional evaluation evidence. It checks member paths, contents and ZIP integrity before publishing the local file. |

## Safe description

Call this a local, fictional-evidence academic prototype for B2B contract review with human approval. Its model findings are not legal advice, compliance certification or evidence of real-world operational performance. The hybrid provider is an explicitly authorized Groq Free route plus local Ollama; no paid fallback is configured. Cloud routing defaults off. See [setup](SETUP_AND_TROUBLESHOOTING.md), [model inventory](MODEL_INVENTORY.md), [evaluation](EVALUATION_REPORT.md), and the [acceptance ledger](ACCEPTANCE.md).
