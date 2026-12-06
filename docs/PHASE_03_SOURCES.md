# Phase 03 — immutable sources and local retrieval

31 October 2026. **Verified:** 48 backend checks, two real Edge browser journeys and the production build passed. This phase does not implement a compliance audit or approve a contract.

## Run locally

From the repository root, stop API/worker before upgrading:

```powershell
.\.venv-v3\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv-v3\Scripts\python.exe scripts/upgrade_v3.py
.\.venv-v3\Scripts\python.exe scripts/prepare_embeddings.py
.\scripts\dev_v3.ps1 -Development
```

Upgrade makes a SQLite-consistent backup before migrating to `0003_sources`. Existing records and accounts are preserved. Sign in at `http://127.0.0.1:5173`, open an accepted contract and use **Source library**. Credentials remain in the ignored runtime account files described in `PHASE_02_ACCOUNTS.md`.

Setup downloads the pinned Chroma MiniLM archive, verifies SHA-256 `913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3`, and installs ONNX files and a manifest under `.runtime-v3/models/all-MiniLM-L6-v2/onnx`. Partial bytes survive disconnects and HTTP Range resumes them. Extraction publishes a complete directory; repeated setup verifies installed hashes. The archive remains available locally. Runtime embedding/search never downloads weights or calls a hosted embedding API. Weights, indexes and sources are Git-ignored.

The first 30 October download failed with a remote connection reset. Setup completed on 31 October after resume support was added. Partial weights were never treated as an installed model.

## Behavior and boundaries

- PDF, DOCX and UTF-8 TXT uploads preserve original bytes, hashes, ownership and immutable versions. Repeating an upload key is idempotent; a conflicting payload fails. Identical bytes on an existing document reuse its version. Changed bytes create new references. Visibility and cloud consent cannot silently change on a new version; new documents default to private.
- Server-generated paths stay outside public directories. Original downloads verify the stored hash. Documents, chunks, jobs, events, downloads and searches require live SQL membership and contract access.
- Defaults are 10 MB, 30 PDF pages and 50,000 extracted characters. `PG_SOURCE_MAX_BYTES`, `PG_SOURCE_MAX_PAGES` and `PG_SOURCE_MAX_CHARS` may reduce these limits; UI limits come from the server. DOCX expansion, member paths, entities and embedded objects are bounded/rejected. Parsing runs in a subprocess with a 45-second deadline.
- PDF page, TXT line and DOCX paragraph/table-cell/header/footer locations are preserved, including empty sections. Image-only PDFs return `ocr_needed`; corrupt input fails visibly. DOCX tracked changes, content controls, text boxes and text-bearing notes/comments require review instead of silently losing clauses. OCR itself is not implemented.
- Actual MiniLM tokenization bounds chunks to 220 content tokens with 30-token overlap and a 256-token embedding limit. References are deterministic within a document version. SQLite stores text/provenance; Chroma stores local vectors and version/configuration metadata.
- Parsing, chunk creation and indexing have durable checkpoints. Worker leases fence stale commits. Failed jobs can resume. Index rebuild reuses parsing and skips unchanged vectors; model/source fingerprints invalidate stale index entries.
- Search first resolves permitted IDs in SQL, filters before vector ranking, intersects returned IDs, and reauthorizes before responding. Missing/incomplete indexes fail explicitly. Retrieved passages do not establish absent clauses or full audit coverage. `POST /api/v1/contracts/{id}/search` returns a queued job (202); poll its authorized `/api/v1/jobs/{id}` or consume its SSE stream. Completed result text is resolved from SQL on each read; stored job results contain source IDs only. Search jobs are private to their submitting user.
- All embedded Chroma access belongs to the single worker. A lifetime OS lock complements fenced SQLite leases and prevents overlapping processes from sharing the index. The first multi-version browser run found a genuine stale-index error with API/worker access from separate processes; the queued-search design fixes that ownership boundary. The failed log is retained as `logs/v3-phase02/browser-oct31-sources.txt`.
- React shows actual upload bytes, parse/index/job states, original downloads, cancel/resume, immutable new versions, index rebuild and selected-version citations/search. Permission refresh removes evidence that is no longer visible.

## Verification

```powershell
.\.venv-v3\Scripts\python.exe -m pytest backend/tests -q
.\.venv-v3\Scripts\python.exe scripts/prepare_phase02_smoke.py
cd frontend
npm run build
npm run test:e2e
```

- Fourteen parser/ingestion checks passed (`logs/v3-phase02/source-regression-oct31.txt`), including real subprocess parsing, original preservation, permissions, reduced limits and unsupported DOCX rejection.
- Five local embedding/setup/integration checks passed (`logs/v3-phase02/live-retrieval-oct31.txt`) using actual MiniLM and Chroma. They cover scoped search, distinct version references, unchanged-vector reuse, cross-contract/private denial and revocation between ranking and response.
- An injected crash after a real vector write recovered without repeating parsing or embedding. This is fault injection, not an OS process-kill claim. The earlier Phase 01 process-kill check remains separate.
- The local retrieval test rejects hosted HTTP requests. A full application lifecycle with OS networking disabled remains a Phase 07 gate.
- Final full backend suite: **48 passed**, 233.01 seconds, including queued search and an actual second-process lock check (`phase03_evidence/backend-tests.txt`). A mixed text/image-only PDF fixture correctly failed as OCR-needed. One existing Starlette/httpx deprecation warning remains; dependency consistency passed.
- Final Edge suite: **2 passed**, 57.1 seconds including startup (`phase03_evidence/browser-tests.txt`). Accounts/invitations/privacy and upload → index → citations → search → new version → partner-private denial were checked against real API/worker/frontend processes. Mobile navigation/sign-out and 390px overflow checks passed. Screenshots `logs/v3-phase02/sources-desktop.png` and `sources-mobile.png` were visually inspected. Test-owned services stopped afterward.
- The initial browser locator and cold-start assertion failures remain in local logs, alongside the genuine Chroma process-ownership failure. Final checks use queued search and wait for its actual result. Two observed browser-search times were 2112/2095 ms; these are smoke observations under concurrent development tests, **not** formal cold/warm/p95 benchmarks or latency acceptance.
- TypeScript/Vite production build passed. Browser fixtures are isolated fictional databases; live user accounts and records are never reset. The complete local source flow uses no Groq or other hosted inference calls.

Later phases must bind audit bundles to exact contract versions, populate requirements, run the real three-model audit, implement revisions/approvals/chat/exports and verify offline/evaluation gates. Source sections retain `not_processed` inventory state: parsing is not extraction or completed coverage.
