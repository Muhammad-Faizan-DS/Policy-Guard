# PolicyGuard AI — Phase 1 delivery

Implemented in the local working tree on `codex/development-2026-10-09`, based on `37c1d28d2415ca07e1f096b917f472da3906e33f`. Verification date: 12 October 2026. Phase 1 was explicitly authorized after the Phase 0 assessment. Phase 2 has not started. Changes are not committed or pushed.

## What works

- TXT, PDF and DOCX uploads preserve original bytes and immutable version metadata. Repeated identical content reuses the same version; changed content linked to an existing document creates a child. Stale parent updates fail explicitly. A matching filename alone never merges unrelated documents.
- Normalized text contains stable source/chunk IDs and exact character offsets. PDF pages and DOCX paragraphs/table cells carry actual source locations. DOCX does not invent page numbers. Citation validation resolves an existing version, source, chunk and exact quote; it does not judge whether a finding follows from that quote.
- A separate catalog contains twelve official-source-matched excerpts from historical GDPR Article 13(1)(a–f) and 13(2)(a–f), with heading/exception context and separately labeled explanations. The raw XML checksum is verified on load. Independent human/legal review remains pending; see [source record](../data/references/README.md).
- Policy and reference retrieval both require the selected document and framework version. Persistent caches include scope/configuration identities. Cached embeddings survive process restarts; duplicate ingestion avoids additional embedding work. Unknown framework revisions are rejected.
- API and Streamlit share the evidence service. The document tab supports upload targets, version history, original download, normalized text, framework context and exact citations. Changing the selected version or query hides stale evidence.
- Existing uploaded Chroma chunks remain accessible through a separately labeled legacy UI/tool path. They cannot be treated as exact versioned citations; re-uploading the original creates traceable records.
- The existing regulation search API now reranks once and honors the requested result count. Its inherited summaries are marked explanatory legacy material. Full-audit answer caching is disabled: `use_cache=true` is rejected before an LLM call, and the default is false.

## Run and try it

Run from the repository root using the existing environment:

```powershell
.\venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open **Document RAG Ingestion**, upload a UTF-8 TXT, text PDF or DOCX, and choose the historical Article 13 framework. Search for a disclosure such as retention or contact details. Inspect the policy and official excerpts, locations and citation IDs. To revise, choose **New version of …** before uploading changed content. Select the older version to retrieve its evidence and download its unchanged original.

Identical bytes uploaded with no document ID are content-deduplicated, even if renamed; the first stored filename remains. To associate changed bytes with an existing document, explicitly choose that document or send its ID. A retry after indexing failure can reuse the preserved source and finish indexing.

The API can run separately:

```powershell
.\venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8000
```

Interactive contracts are available at `http://127.0.0.1:8000/docs`.

| Method and path | Input / result |
| --- | --- |
| `POST /api/v1/documents` | Multipart `file`, optional existing `document_id` and expected `parent_version_id`; returns hash, version IDs, duplicate/index status and warnings |
| `GET /api/v1/documents` | Latest version per document and current index status |
| `GET /api/v1/documents/{document_id}/versions` | Version history and chunk counts |
| `GET /api/v1/document-versions/{version_id}` | Metadata, normalized text and source spans |
| `GET /api/v1/document-versions/{version_id}/original` | Original bytes, checked against stored SHA-256 |
| `GET /api/v1/frameworks` | Active framework version, scope and review status |
| `POST /api/v1/evidence/search` | JSON `query`, `document_version_id`, `framework_version_id`, optional `n_results` (1–20) |
| `POST /api/v1/evidence/validate` | JSON `version_id`, `source_id`, `chunk_id`, `start`, `end`, `quote` |

An evidence request uses real IDs from upload and framework responses:

```json
{
  "query": "How long is personal data retained?",
  "document_version_id": "<version_id from upload>",
  "framework_version_id": "<version_id from frameworks>",
  "n_results": 3
}
```

There is no new audit/repair endpoint in this phase. The existing `/audit` and simple-question UI retain the baseline workflow; the scoped evidence endpoint does not imply those audits already use the new critic or review states.

## Storage and resource rules

`POLICYGUARD_DATA_DIR` defaults to ignored `./policyguard_data`. It contains `documents.sqlite3` (versions and derived caches), `originals/<sha256>` and `vectors/`. Checkpoints and legacy Chroma collections keep their existing paths. Original archives use generated hashes, never uploaded paths. Archive hashes are checked on download and duplicate reuse. Back up the entire data directory together; immutable application records are not tamper-proof against someone who can directly edit local files.

Limits: 10 MiB upload, 1,000,000 extracted characters, 300 PDF pages, bounded DOCX archive sizes/compression, query length 10,000 characters and at most 20 results. Empty, malformed, encrypted PDF, unsupported formats, path-like filenames and no-text documents fail explicitly. PDF OCR is not implemented. DOCX body paragraphs and table cells are extracted; headers, footers, text boxes and nested tables are outside the current extraction scope and produce a warning. Parser work is bounded by these limits but is not isolated in a hardened worker process with a wall-clock timeout.

The pinned evidence embedding model is `sentence-transformers/all-MiniLM-L6-v2`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, normalized on CPU. Runtime identity also includes the sentence-transformers package version and preprocessing profile. Existing model files were already cached on the development machine. First use on another machine may require the model download; unavailable models produce an explicit indexing error, with any already preserved upload available for retry.

Retrieval returns raw cosine similarity, not confidence or legal correctness. Document retrieval counters are cumulative per ingestor; reference retrieval counters cover the current request. Embedding counters are shared by both indexes and must not be summed. No audit token counts, benchmark accuracy or performance gains are inferred from these counters. The catalog currently serves one active revision; old framework IDs are rejected rather than silently mapped to a new source. Historical multi-catalog serving remains future work.

## Verification

The final full regression suite passed: **156 tests, 13 deprecation warnings, 70.70 seconds**. This includes the 114 inherited tests plus 42 Phase 1 tests. The earlier full run passed 152 tests in 184.81 seconds; after adding cache-identity/restart and Streamlit interaction checks, the focused Phase 1 run passed 42 tests in 63.22 seconds. These run times are test execution observations, not application performance comparisons. `git diff --check` also passed.

The new foundation/API/UI tests use synthetic documents and real temporary SQLite/Chroma stores. Most use deterministic test-only vectors to verify isolation and citation invariants, not semantic quality. Tests cover TXT, multipage PDF, blank/encrypted PDF, DOCX paragraphs/tables, archive limits, filenames, duplicates, child versions, stale parents, offsets, forged citations, source checksum changes, cache scope/configuration changes, missing embeddings, preserved-source retries, multipart endpoints and stale UI evidence. All default stores are redirected before test-module imports, so tests do not write application originals/checkpoints/KG.

Run them with:

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe scripts/evidence_smoke.py --ui
```

The second command uses **real cached MiniLM embeddings** and temporary stores, with no LLM inference. It is offline and requires the pinned model to be cached. On 12 October it passed upload, duplicate reuse with zero additional embeddings, two preserved versions, original-byte download, selected-version retrieval, four exact citation validations, retrieval-cache reuse/invalidation and actual `app.py` interaction through Streamlit AppTest. The retention query's top reference was `GDPR-13-2-a`.

One smoke-run measurement: first upload 16.894 s (including model initialization), first retrieval 0.919 s, repeated retrieval 0.085 s. This is a single synthetic smoke run, not a controlled benchmark, p95, quality evaluation or demonstrated speedup over the baseline. AppTest verifies component rendering and interaction; browser screenshot/layout inspection was not performed in this phase. No paid API was called and no package upgrades were needed.

Local evidence files are ignored under `logs/phase1/`: `pytest.txt`, `pytest.xml`, `targeted-tests.txt`, `real-smoke.txt`, and the final regression log/XML. Deprecation warnings concern existing FastAPI test-client integration, PyPDF2 and PDF report APIs; they did not cause test failures.

## Remaining boundary and next phase

Phase 1 delivers evidence retrieval and exact source validation. Independent legal/source review remains pending. It does not establish legal applicability, finding support, complete GDPR coverage or implemented organizational controls. Baseline critic fail-open behavior, missing critic evidence, implicit review resume/approval reuse and audit API review-state problems remain Phase 2 work (B01–B05 and related items in the baseline). Source-to-finding validation, structured categories and reliable review states must be implemented before describing audit findings as verified. Repairs, re-audit, full workspace/report redesign and evaluation remain later phases.

Stop at this phase's delivery gate. The next approved work should be structured evidence-bound auditing and a critic that returns `NEEDS_REVIEW` when validation fails.
