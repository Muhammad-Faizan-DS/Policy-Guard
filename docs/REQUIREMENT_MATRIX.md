# Requirement-to-feature-to-evidence matrix

This is a navigation index; the detailed acceptance evidence and gate states live in [ACCEPTANCE.md](ACCEPTANCE.md). `verified` here means the cited development fixture/check was observed, not production readiness or general model accuracy.

| Requirement | Feature area | Implementation | Evidence / current limit |
| --- | --- | --- | --- |
| A00–A02: architecture and feasibility | Specification, host/model pilot | `docs/ARCHITECTURE.md`, `scripts/doctor.py`, `scripts/pilot.py` | `docs/PILOT_REPORT.md`; pilot feasibility only |
| A03: reproducible foundation | Setup, migrations, worker, UI | `backend/app`, `backend/migrations`, `frontend`, `scripts/upgrade_v3.py` | `docs/PHASE_01_FOUNDATION.md`; clean setup and build evidence |
| A04–A06: identity and scope | Sessions, roles, organizations, party-specific contract access | `backend/app/business.py`, `backend/app/security.py` | `docs/PHASE_02_ACCOUNTS.md`; real Edge checks on separate and unrelated accounts |
| A07–A08: immutable evidence and retrieval | Upload/parser, source versions, permission-filtered index | `backend/app/ingestion.py`, `backend/app/parsing.py`, `backend/app/local_retrieval.py` | `docs/PHASE_03_SOURCES.md`; real local retrieval and access regressions |
| A09–A11: controlled model audit | Groq/Ollama adapters, queue, audit workflow, critic and validators | `backend/app/model_adapters.py`, `backend/app/audits.py`, `backend/app/audit_workflow.py`, `backend/app/audit_scope.py` | `docs/PHASE_04_AUDITS.md`; bounded fixture, injected failures, no broad accuracy claim |
| A12–A14: human review and artifacts | Decisions, immutable revisions, two-party approvals and exports | `backend/app/reviews.py`, `backend/app/revisions.py`, `backend/app/exports.py` | `docs/PHASE_05_REVIEWS.md`; development accounts and approved-version fixture |
| A15–A16: cited answers and user journey | Authorized contract chat and React workspace | `backend/app/chat.py`, `frontend/src/` | `docs/PHASE_06_CHAT.md`; actual Edge journey, access scope and citations |
| A17–A18: performance and disconnected mode | Benchmarks, cache, offline profile and process guards | `scripts/benchmark_phase07.py`, `scripts/verify_phase06_evidence.py --offline`, `scripts/offline_guard/sitecustomize.py` | `docs/PERFORMANCE_REPORT.md`, `docs/OFFLINE_RUNBOOK.md`; latency target miss and physical network isolation pending |
| A19: evaluation | 30-case fictional dataset and real-provider evaluator | `data/evaluation_v1/bundles.json`, `scripts/run_evaluation_v1.py`, `scripts/summarize_evaluation_v1.py` | All 90 case/variant results in `docs/phase08_evidence/`. Author labels, 17 held-out finding classifications and zero held-out revisions. [Scoring and limitations](EVALUATION_REPORT.md) |
| A20: final release | Clean setup and end-to-end gates | `docs/SETUP_AND_TROUBLESHOOTING.md`, this matrix and acceptance ledger | `docs/RELEASE_STATUS.md`; keep NOT READY while required gates remain partial |
