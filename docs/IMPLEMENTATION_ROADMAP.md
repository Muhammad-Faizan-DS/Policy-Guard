# PolicyGuard AI — implementation roadmap

**Status: Phase 1 implementation authorized and delivered on the development branch.** See [Phase 1 delivery and verification](PHASE_1_FOUNDATION.md). Independent human/legal catalog review remains pending. Phase 2 onward remains proposed and has not started. Each phase ends with a summary, test results and an approval gate. Baseline defect IDs refer to [PHASE_0_BASELINE.md](PHASE_0_BASELINE.md).

## Scope and resource budget

Deliver one complete document-review workflow on the existing stack, with `llama3.2:3b` through Ollama. Use a single model sequentially, cached CPU MiniLM embeddings, a small reference corpus and bounded contexts. No paid API, cloud service or subscription should be required. Keep optional Gemini support compatible but out of the default demo/evaluation.

A narrow GDPR privacy-notice disclosure subset, potentially centered on Article 13, is a candidate first framework because the repository already has a GDPR lookup. This is a proposed scope, not a legal interpretation or a verified corpus. Before selecting 10–15 requirements, obtain and manually check exact official passages, applicability and identifiers from the [official EUR-Lex regulation record](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng). That page was blocked by a verification screen during Phase 0; no requirements were verified from it in this assessment. If official sourcing cannot be completed, explicitly label a separate illustrative demonstration framework; do not relabel existing summaries as official law.

Distinguish official passage, simplified explanation and invented demonstration scenario in storage, prompts, UI and reports. Do not claim regulatory coverage beyond the scoped requirements, or that rewritten policy language proves an implemented organizational control.

Planning estimate for one student: approximately 100–120 focused hours across six weeks, including manual review and a final buffer. These are planning estimates, not measured development durations. The schedule is contingent on access to reference text and satisfactory small-model output.

| Week | Phase / allocation | Outcome |
| --- | --- | --- |
| 1 | Phase 0 complete; Phase 1, about 18–22 h | Traceable documents, source catalog and retrieval foundation |
| 2 | Phase 2, about 20–24 h | Typed extraction/auditing and critic that fails closed |
| 3 | Phase 3, about 16–20 h | Reviewable repairs, immutable revisions and re-audit |
| 4 | Phase 4, about 16–20 h | Shared UI/API workflow, honest metrics and reports |
| 5 | Phase 5, about 16–20 h | Reviewed dataset, reproducible three-configuration comparison |
| 6 | Phase 6, about 12–16 h | Regression testing, reproducible demo, viva material and buffer |

Use the initial budget for correctness and end-to-end reliability. Defer additional frameworks, web search during audits, large-model comparison, multilingual output and expanded KG reasoning if they threaten completion.

## Phase 0 — completed assessment

Delivered the baseline, architecture, roadmap and contribution matrix. Existing tests: 114 passed; targeted diagnostics exposed defects beyond suite coverage. Keep this commit and evidence as the pre-semester reference point. Do not present future fixes or performance gains as already achieved.

## Phase 1 — documents, source references, versioning and RAG

**Approved scope (implementation details and limits are in the Phase 1 delivery record):**

1. Add typed document/version/source-location records and a small SQLite metadata repository in new focused modules (suggested `domain/` and `storage/`; names remain implementation choices). Leave the existing checkpoint database schema under LangGraph's control.
2. Extend `rag/document_ingestor.py` to preserve originals under generated IDs, hash content, detect duplicate versions, and return explicit extraction outcomes. Maintain the current TXT/PDF/DOCX entry points through adapters.
3. Store normalized extracted text with stable offsets and page/paragraph/table metadata. Preserve original bytes separately; extraction offsets refer to the declared normalized representation, not an invented byte position in a PDF. Reject unsupported, empty, over-limit and malformed inputs explicitly.
4. Introduce the manually verified 10–15 requirement catalog with framework/version IDs, official URLs, section identifiers, exact passages and verification status/date. Existing `regulations.py` summaries remain clearly marked legacy explanatory material.
5. Extend `vector_store.py` and uploaded search to filter by selected framework/document version, return stable IDs and exact evidence spans, and avoid duplicate embeddings. Fix double reranking at `api/routes/search.py` (B09).
6. Key derived embeddings by content hash, embedding model/version and preprocessing/chunk settings. Key retrieval results by query, document version, framework version, retrieval configuration and index revision. Keep full-audit answer caching disabled or isolated until safe verification-state handling exists.
7. Update API upload/search schemas and UI ingestion feedback only as required to expose this foundation. Add safe storage ignore rules before writing originals. Do not reorganize the whole UI in this phase.

Acceptance checks:

- Identical upload twice returns the same version identity with no additional embeddings; changed content creates a new child version without changing original bytes.
- Test TXT, multipage PDF, DOCX paragraphs/tables, duplicate filenames, empty text, invalid extensions/content, oversized uploads and path-like filenames using synthetic fixtures.
- Citation lookup resolves to an existing version/span and exact quote; fabricated IDs or mismatched quotes are rejected.
- Retrieval cannot mix document versions or framework revisions; cache misses occur when either changes.
- Missing embedding models, corrupt files and scanned/no-text PDFs produce explicit outcomes; OCR is optional and may remain unsupported.
- Source catalog review verifies every official passage. Demonstration requirements are marked illustrative; no unsupported “verified” badge.
- Existing tests remain useful; isolate default test stores and fixed test filenames so running tests cannot mutate user data.

**Gate:** show upload -> stored original/version -> retrieved exact evidence, source-review record, tests and remaining limitations. Stop for approval. B01–B05 remain blockers for claiming verified audits until Phase 2.

## Phase 2 — structured auditing and evidence critic

Map to `agent.py`, `config.py`, `llm_factory.py`, `tools.py`, `api/schemas.py` and `api/routes/audit.py`; move reusable validation/service logic into small modules rather than adding more UI logic.

- Add policy extractor role producing validated statements linked to source spans. KG triplets are optional supporting data, not a substitute for policy statements.
- Define four-category findings, requirement ID, policy/reference evidence IDs, reasoning, uncertainty and independent verification state. Preserve both raw model output and validated results for debugging.
- Feed an explicit immutable evidence bundle to the auditor. A finding of MISSING must cover the selected requirement's relevant document scope, not merely an empty top-k result.
- Implement source-to-finding validation before the critic. The critic receives the actual policy and reference passages, proposed finding and validation results.
- Resolve B01/B02/B08: malformed, absent, contradictory or uncertain critic responses become `NEEDS_REVIEW`; no default approval. Bound structured parsing attempts and initially allow at most **one** automatic critic-driven revision.
- Resolve B03/B04/B05/B10/B15: new audit IDs, separate counters, explicit resume authorization, audit-scoped approval and no reuse of approval across versions; API returns review/error states and honors framework selection.
- Add explicit model timeouts, per-run call ceilings and bounded context/output. Include nested KG/model calls in the budget if enabled. Catch and classify timeout/model-down/parse/context-budget failures.
- Treat uploaded/reference passages as untrusted data, delimit them from system instructions, limit tools to the audit scope and validate all emitted IDs. Prompt wording alone is not a sufficient defense.
- Use one Ollama model sequentially. Preserve the existing simple-question path where useful, but label its output separately from a full evidence audit.

Acceptance checks:

- Malformed critic response, model timeout, empty retrieval and forged quotes cannot produce verified output.
- A new input never resumes a pending human review implicitly. An approved older audit does not approve a newer one.
- API and UI expose the same categories, verification states and immutable evidence IDs.
- At most one critic retry and an explicit total-call budget are enforced independently of tool steps.
- Existing tests that require unsafe behavior (`empty messages -> PASSED`, missing retrieval -> no review) are replaced with documented safety expectations, not silently retained.
- Run small real-model examples from the development set; report failures and latency, without claiming benchmark accuracy.

**Gate:** demonstrate all four categories, critic rejection/uncertainty, missing-source handling and reliable review interruption. Stop for approval.

## Phase 3 — repairs, human decisions and re-audit

Add repair writer and explanation roles to the graph and shared service; extend SQLite records and UI/API review actions. Reuse the report editor's useful interaction pattern, not its global approval flag.

- Generate targeted before/after clause proposals grounded in the same requirement and policy context. Preserve surrounding meaning and mark unresolved organizational facts as decisions for a reviewer.
- Use the existing evidence critic role to check repair proposals as well as findings. Apply the same citation and structured-output validation. A failed/uncertain repair remains reviewable but cannot be labeled verified.
- Explanation agent produces concise, evidence-linked explanations; it cannot introduce new requirements or findings. Optional Roman Urdu is deferred until grounded English explanations work.
- Store accept/edit/reject decisions, reviewer action timestamp, rationale, audit ID and expected base version. Editing a proposal invalidates prior proposal verification and requires revalidation/review.
- Apply only explicitly approved text to a new version in a transaction; prevent stale-version updates, conflicting/overlapping patches and double application. Never overwrite an original.
- Re-audit the new version under a new audit ID, linked to the previous version/audit, and show changes in findings. Do not interpret an improved document as implemented controls.

Acceptance checks: restart preserves decisions; rejected proposals leave documents unchanged; original hashes never change; conflict/stale approval produces a clear error; revised exports match approved edits; re-audit uses the revised version exclusively.

**Gate:** demonstrate one accepted, one edited and one rejected proposal, version comparison and linked re-audit. Stop for approval.

## Phase 4 — review workspace, optimization and reporting

Refactor `app.py` around shared services, retaining FastAPI and Streamlit. Provide Dashboard, Upload, Framework, Run Audit, Findings/Evidence, Improvements, Human Review, Versions, Re-Audit, Evaluation/Performance and Export sections. These can be grouped navigation views rather than eleven simultaneously heavy tabs.

- Fix B11/B12: structured report data, Unicode fonts/sanitization policy, full evidence references and review state in Markdown/PDF; async-aware tracing; one measurement boundary for API/UI/CLI.
- Show exact passages beside findings and proposals, with selectable source locations. Clearly label proposed, reviewed and uncertain outcomes.
- Record real per-run wall time, every LLM call, provider token usage when supplied, cache hits/misses and failures. Missing token metadata is `unknown`, not zero. Track model load separately when available; separate warm/cold runs.
- Cache document embeddings and version-scoped retrieval; limit context and candidate counts; load shared CPU models once per process. Avoid five simultaneous model instances and repeated reranking.
- Render median/p95 only from collected samples with sample count and timing definition. Do not substitute auditor iterations or tool count for LLM call count.
- Enforce upload/resource limits and safe error messages consistently across entry points. Keep localhost binding as the default academic deployment.
- Fix the declared `ddgs` dependency and container command/path configuration if Docker remains in the demo; document tested local commands regardless. Reproduce dependencies in a separate environment before changing major versions.

Acceptance checks: end-to-end UI actions reach the same service used by API; model-down failures are explicit; metrics reconcile with instrumented fake and real calls; cache invalidation works; rendered reports preserve exact findings and evidence. Perform browser UI and PDF visual checks, not only byte assertions.

**Gate:** demonstrate the full workspace and measured resource/latency behavior on the student's machine. Stop for approval.

## Phase 5 — evaluation and error analysis

Add proposed `evaluation/` cases, runner, scoring and results manifest. No such artifacts or results were created in Phase 0.

Dataset target: **60 manually reviewable cases**, 20 development and 40 held out. Aim for 5 development and 10 held-out cases per category. Stratify by requirement, vary document structure, include paraphrases, conflicting clauses, missing coverage, ambiguity and adversarial document instructions. Keep closely related scenario/template families in one split to avoid leakage.

Each case records scenario/group ID, split, policy text/version, requirement ID, expected category, expected policy/reference spans, expected uncertainty/review behavior, label origin and human-review status. Synthetic drafts are explicitly `synthetic_unreviewed` until a person checks labels/evidence. Self-review is disclosed; a second reviewer is desirable where feasible, never claimed without evidence.

Freeze held-out cases and hashes before tuning is finished. Use only development cases for prompt/threshold changes. Keep a small manually readable error-analysis sheet and report ambiguous labels honestly.

Comparable configurations:

| Mode | Inputs and processing | Controls |
| --- | --- | --- |
| A: direct LLM | Same policy and task/requirement identity, no reference passage retrieval, no critic | No hidden tools, cache or retrieval calls |
| B: RAG | Same policy plus selected reference passages, auditor without critic | Same retriever, model and decoding settings as C |
| C: RAG + critic | B plus evidence critic and bounded revision | Report added calls/cost; do not hide failures or reject-only cases |

Use the same frozen cases/model, temperature, extraction inputs, category schema and output budget where applicable. Disable answer caching for quality comparisons. Share/capture B/C retrieval bundles for fair comparison; benchmark warm/cold caching separately. Log run IDs, source hashes, prompts, settings, seed when supported, raw outputs, validation failures and timing. Never promise deterministic LLM results solely because temperature is zero.

Metric definitions before execution:

- **Accuracy / macro-F1:** report across the four categories, with per-class counts and confusion matrix. Invalid outputs and abstentions must remain visible in the full-case denominator/error accounting; do not drop them to inflate scores.
- **Citation validity:** fraction of emitted citations whose source ID/version/span/quote validates. Report citation coverage too; zero citations must not yield 100% validity. For A, reference citation validity is N/A unless it actually emits references; report unsupported reference claims separately.
- **Evidence support rate:** fraction of evaluated substantive findings supported by both applicable reference and policy evidence (or a justified absence assessment). Human review of support is distinct from the critic's self-assessment. Define the annotation rubric and denominator.
- **Unsupported finding rate:** substantive findings judged unsupported divided by substantive findings reviewed; keep missing/invalid output counts separately.
- **Appropriate uncertainty:** measure whether ambiguous/insufficient-evidence cases receive UNCLEAR/NEEDS_REVIEW as expected, and whether clear cases are unnecessarily deferred. Report false certainty and false deferral.
- **Latency / calls:** median and p95 wall time, sample count, timeout/failure rate and actual LLM calls per audit; report tokens only when supplied. Distinguish successful-run and all-attempt statistics.

Acceptance checks: scorer unit tests on hand-calculable fixtures; fresh-process reproduction of a small subset; saved raw outcomes for all attempted cases; transparent failures, label provenance and limitations. Any 8B comparison is optional and separate from the required A/B/C comparison using 3B.

**Gate:** review measured results and error analysis without claims that RAG/critic must outperform. Stop for approval.

## Phase 6 — final validation, demonstration and viva

- Complete regression tests, prompt-injection/invalid citation cases, upload limits, persistent review, model-down/timeouts, Unicode exports and stale-version handling.
- Reproduce setup from a clean environment with an explicit tested dependency set; document one-time model downloads and offline limits. Verify only the supported formats/configurations claimed in the README.
- Provide a deterministic synthetic demo fixture and a realistic live-model demonstration; distinguish expected scenario labels from actual generated results.
- Prepare a walkthrough: original upload -> exact evidence -> supported/conflicting/missing/unclear findings -> critic uncertainty -> repair proposal -> human edit/reject/accept -> new version -> re-audit -> report -> benchmark.
- Prepare viva notes explaining why LangGraph state/edges, why RAG is needed, limits of citations, why the critic may fail, why approval is explicit, dataset labeling, baselines and observed tradeoffs.
- Update [EXISTING_VS_NEW_FEATURES.md](EXISTING_VS_NEW_FEATURES.md) with implemented files/commits and evidence, preserving credit for the original repository. Replace marketing claims with measured scope and limitations.

Final acceptance requires a reliable full local workflow, exact provenance, preserved originals, no silent approval, reproducible tests/evaluation and an honest limitations section. Until these gates pass, describe PolicyGuard AI as under development rather than production-ready or legally certifying.
