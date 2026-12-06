# PolicyGuard AI — Phase 2 structured auditing

Development branch: `codex/development-2026-10-09`. Phase 2 extends the Phase 1 working tree; original document storage and prior user files remain intact. Changes are local, not committed or pushed. Phase 3 repairs/re-audit are not implemented here.

## Workflow and verification semantics

The new LangGraph workflow in `auditing/service.py` runs preparation, policy extraction, auditing, deterministic source validation and an independent critic sequentially. A critic rejection can request one auditor revision followed by one more critic call. Invalid JSON, unknown IDs, incorrect quotes, unknown scope, incomplete extraction for an absence claim, model failures and context limits stop the run for review. The critic receives actual policy passages, official requirement text, headings, applicability context, proposed findings and source-validation status.

`domain/audit.py` defines strict output schemas for extracted statements, four finding categories (`SUPPORTED`, `CONFLICTING`, `MISSING`, `UNCLEAR`) and per-requirement critic judgments. A model cannot add unrecognized fields or omit a selected requirement. Source handles are bound to the stored document/framework versions. Deterministic validation builds complete citation objects from exact, unambiguous matches in those sources. A reference quote must belong to the finding's requirement. Supported/conflicting findings require policy evidence; an absence claim requires full-scope reasoning and extraction without warnings.

Retrieval supplies an evidence candidate set, but the auditor receives **all spans of the bounded document** and all selected official clauses. It cannot infer absence from an empty top-k search. Empty retrieval stops verification. Documents too large to include fully stop with `DOCUMENT_BUDGET`; there is no silent truncation or positive absence verdict on partial text.

The extractor sees policy passages and requirement topics, not official clauses to mistake for policy statements. Local Ollama decoding uses the JSON schema and constrains citation handles/quotes to the supplied evidence. The independent Python checks still reject mismatched handle/quote pairs, wrong source kind or wrong requirement. Constrained decoding guarantees neither the correctness of an extracted paraphrase nor substantive support for a finding; those remain critic/human review concerns.

All evidence and earlier model output enter as untrusted user-message data, separate from system instructions. The structured graph has no tool-execution, web search, KG extraction or document-writing nodes. Model output cannot invoke a tool, change versions or submit a review. These boundaries reduce prompt-injection impact; they do not prove that a model's interpretation is immune to adversarial text.

There are two distinct states:

- **Machine verification:** `MACHINE_CHECKED` only when schema, source validation and every required critic judgment succeed without uncertainty. Otherwise `NEEDS_REVIEW`. This is an automated check, not a legal verdict.
- **Review lifecycle:** completed audits stop at `NEEDS_REVIEW`, because the historical reference catalog still has independent human/legal review pending. Explicit acknowledgment records `REVIEWED`; rejection records `REJECTED`. Neither action upgrades machine verification, alters the policy or certifies compliance.

Each run has a new audit ID. Audit snapshots, raw model outputs, per-call measurements and review decisions are stored in a new `audits` table in Phase 1's SQLite database. The audit graph ends at the persisted review boundary; it does not silently resume on another input. Review is an explicit service operation with expected revision and exact document/framework versions. An already-reviewed, stale or mismatched request returns a conflict. A process interruption may leave `RUNNING`; the UI labels this as incomplete, not verified. Retrying starts a new audit.

## Bounds and measurements

The initial local-hardware limits in `config.py` are:

| Limit | Value |
| --- | --- |
| Selected requirements per audit | 1–3 |
| Complete normalized document | 2,400 characters |
| Input prompt, including instructions/schema | 6,000 UTF-8 bytes |
| Model context | 8,192 tokens |
| Output budget per call | 1,400 tokens |
| Dispatched model calls per audit | At most 5 |
| Automatic critic-driven revisions | At most 1 |
| Client deadline per model call | 120 seconds |

The input byte cap is deliberately conservative relative to token capacity, with room for chat framing and output. Complex evidence or multiple long requirements can exceed it and return `CONTEXT_BUDGET`; choose fewer requirements/a shorter complete document. These bounds apply to the new document audit, not to the inherited general-purpose tool conversation.

`auditing/runtime.py` serializes structured-audit inference within the process and uses an asynchronous request with a client deadline. Transport timeouts are also configured in the shared provider factory. There are no automatic parse retries or semantic answer-cache shortcuts. Ollama schema-constrained generation is used locally; optional Gemini retains strict post-response validation but was not exercised with a paid API. Client cancellation bounds waiting, but does not guarantee that an already accepted Ollama server request immediately stops computing. Multiple application processes have separate locks.

Each attempted call records role, provider/model, status, raw output, latency, whether a request was dispatched and provider token metadata when available. Missing tokens remain `null`. `llm_calls` counts dispatched calls; `call_attempts` also includes attempts blocked before dispatch. Audit wall time includes preparation/retrieval. No nested KG or hidden model call is enabled in this workflow. Records are local debug/audit data and can include policy text; they live under the ignored data directory.

## UI and API

Start the existing Streamlit app and open **Document RAG Ingestion**. Select an immutable document version, then use **Evidence-grounded document audit** to choose requirements and run. The same service used by the API renders categories, reasoning, uncertainty, exact citations, scope and model-call details. Saved audits are filtered by selected document/framework versions. Enter a review rationale and explicitly acknowledge or reject the displayed run.

```powershell
.\venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
.\venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8000
```

| Endpoint | Contract |
| --- | --- |
| `POST /api/v1/audits` | `document_version_id`, `framework_version_id`, unique `requirement_ids` array |
| `GET /api/v1/audits?document_version_id=…` | Saved runs for that document version |
| `GET /api/v1/audits/{audit_id}` | Exact persisted run, including errors and review state |
| `POST /api/v1/audits/{audit_id}/review` | `expected_revision`, exact document/framework IDs, `decision` (`acknowledge`/`reject`), nonempty `rationale` |

Unknown input scope returns 400; absent audit returns 404; stale/mismatched review returns 409. A model/validation failure after an audit starts returns its saved `NEEDS_REVIEW` record with explicit `errors`, rather than claiming successful verification. Ordinary audit execution is synchronous in FastAPI's worker pool; this phase does not add a background-job service.

Example request (replace version placeholders with real upload/catalog responses):

```json
{
  "document_version_id": "<uploaded version>",
  "framework_version_id": "<active framework version>",
  "requirement_ids": ["GDPR-13-2-a"]
}
```

## Inherited workflow fixes

The existing question/report tools remain available separately. They lack the immutable evidence bundle of the new audit, so their critic cannot issue a source-verified pass. Empty/unparseable/contradictory results require review. Missing retrieval now triggers review. A new Streamlit/API/CLI input gets a fresh graph run; no pending checkpoint resumes implicitly, and an older approval cannot bypass the current verdict. Legacy UI review is explicitly bound to the returned run ID. Separate critic-revision accounting prevents tool-loop iterations from masquerading as revision counts.

The legacy `/api/v1/audit` response now includes audit ID, status, review requirement, critic status/feedback and error. Its requested framework is validated and included in the query. The version-bound API is `/audits`; these are intentionally different contracts. Existing tests that asserted unsafe default passes, missing-evidence acceptance or carried approval were changed to assert conservative outcomes.

Baseline defects B01/B03/B04/B05 are addressed by these changes; B02/B08/B10/B15 have a version-bound structured path and conservative legacy behavior. This does not complete Phase 4's report/metric redesign or establish legal accuracy.

## Verification record

Reproduce local checks:

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe scripts/audit_smoke.py
```

The smoke script uses the existing local `llama3.2:3b` and cached MiniLM model, two synthetic development examples and temporary stores. It prints actual outcomes plus complete raw evidence/results for inspection. These examples are not held-out cases or human-verified legal labels. Earlier unsuccessful runs are retained locally under ignored `logs/phase2/`, rather than discarded: the first run produced invalid extractor structure; the next produced identifiers instead of quotations. Both correctly stopped without approval. The extractor and local decoding were then corrected as described above.

Tests use synthetic fixtures and scripted model outputs to exercise all four categories, evidence validation, empty retrieval, malformed/uncertain critic, one revision, timeout/context/call limits, saved review decisions, stale scope, API responses, UI interaction and legacy checkpoint isolation. These control-flow tests do not measure model accuracy. Final regression and real-model observations are recorded here after verification.

Phase 3 should add clause-level proposed corrections, accept/edit/reject actions that create new versions, and re-audit. Phase 2 acknowledgment is deliberately an audit-level review record, not an implemented repair approval.
