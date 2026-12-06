# Offline candidate verification — 5 November 2026

Both configured local fallbacks are installed and have passed actual development checks on the Lenovo T480s. `config/models.yaml` now permits `phi3:mini` and `granite3.3:2b` as verified fallbacks. This establishes the role pilots and local audit below; it does not establish the later revision/approval/avatar/export lifecycle or final performance targets.

| Check | Actual result | Evidence |
| --- | --- | --- |
| Phi Mini Auditor | Four correct 30/60-minute conflict responses, one cold and three warm | `blocker_evidence/phi-pilot.json` |
| Granite 2B Repair Writer | Four actual replacement sentences implementing decision D1, preserving other wording; coding-assistant inspection agrees with the fixture validator | `blocker_evidence/granite-v2-pilot.json` |
| Application offline audit | Qwen extraction → Phi assessment → independent Gemma critique; complete inventory/coverage, conflict, human review required | `blocker_evidence/offline-v9-audit.json` |
| Connection restriction | Verification process denied non-loopback socket connections/DNS; no denied external attempt occurred, all audit model providers were Ollama | `blocker_evidence/offline-verification.json` |

Phi digest: `4f222292793889a9a40a020799cfd28d53f3e01af25d48e06c5e708610fc47e9`, Q4_0, about 2.18 GB installed. Granite digest: `07bd1f170855240f9e162bf54ea494a8bc1c73d8cbd1365d7fccbeb7d2504947`, Q4_K_M, about 1.55 GB installed. Licenses are retained under `docs/model_licenses/`. Existing weights were preserved.

The actual application audit took about 258 seconds during development. Phi's first response added quotation marks inside quote values and was rejected; a specific bounded repair produced exact supported quotations. No source-matching or numeric-validation rule was relaxed. Both the rejected response and valid retry remain in model provenance. The unrelated large-document browser run is separately recorded in `PENDING_BLOCKERS.md`.

Granite's original pilot returned a clause title instead of operative text in all four attempts. Those failures remain in `blocker_evidence/granite-v1-rejected.json`. The successful `bus-repair-v2` experiment explicitly requires the entire replacement sentence in the clause field. An earlier interrupted request is also retained; its long elapsed timeout is not treated as an ordinary model-speed observation.

The completed application verification reused the already passed four-request role pilots after rechecking current prompt hashes, budgets, schema/fact validation and installed model digests. The verification-only readiness override applied to an isolated fictional runtime. Normal configuration was promoted only after the completed report was reviewed. Production cloud consent flags, credentials and user records were not changed.

Reproduce with installed models and local embeddings:

```powershell
.\.venv-v3\Scripts\python.exe scripts/verify_offline_candidates.py
.\.venv-v3\Scripts\python.exe scripts/smoke_phase04.py --offline
```

The connection guard is process-level, not an operating-system network disconnect. Full network-disabled lifecycle verification belongs to Phase 07 after the remaining product features exist. Candidate success is preliminary feasibility, not held-out accuracy, legal certification or a final latency benchmark.
