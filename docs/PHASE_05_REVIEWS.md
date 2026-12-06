# Phase 05 human review revisions and approval

Verified 5 November 2026 on the existing development branch. Scope: the supplied Phase 05 prompt. Phase 06 has not started; release remains NOT READY.

## Implemented behavior

Reviewers record a finding, source references, acting party, action and rationale against an exact version. Accepting a finding confirms its diagnosis; it does not accept a conflicting contract. Conflicts, carried issues and independent-Critic uncertainty need explicit acceptance-as-is from both parties or another revision. A model never selects policy precedence or approves a contract.

The configured Repair Writer runs only from a recorded revision decision. The worker validates exact original spans, authorized decision references and numeric grounding, then presents a before/after diff and writer explanation. Explicit adoption creates a new immutable TXT source and contract version. Original files survive. Indexing automatically queues a full bounded re-audit because clause dependencies are uncertain. Old unresolved issues remain visible; approvals never transfer to a new version.

Approval checks run inside serialized SQLite transactions. Each of two distinct, currently authorized representatives approves the exact latest version and content hash. Duplicate approval returns the original record. Stale versions, changed hashes, revoked assignments and cross-party approval fail closed. Shared party profiles, offices and assignments are snapshotted at each party's approval; subsequent profile edits do not rewrite those records. This is a human review record, not an electronic signature.

React includes version history, decisions, evidence links, independent Critic details, revision diff, adoption/re-audit, cancellation/resumption and approval controls. Permission-checked Markdown, JSON and DOCX exports include selected text, source versions, findings, decisions, accepted revision history, approval snapshots and actual model identities. Restricted profile fields are excluded.

## Actual provider and browser evidence

The successful Edge journey used an isolated fictional school transport agreement. It recorded a decision to change the replacement-bus deadline from 60 to 30 minutes, invoked Groq `openai/gpt-oss-20b`, inspected its diff, adopted version 2, indexed it with real MiniLM/Chroma and re-audited it with Qwen `qwen2.5:3b`, Groq `openai/gpt-oss-120b` and Gemma `gemma3:4b`.

The Auditor called the revised clause aligned. The Critic's schema-valid output incorrectly selected `not_applicable` while explaining the matching deadlines. The workflow preserved that disagreement as unresolved/needs-review. Both fictional party accounts explicitly reviewed and accepted that exact version, including the carried original conflict, before their separate approvals. This demonstrates the human gate; it is not a claim that the Critic was semantically correct.

One complete browser test passed in 2.8 minutes; the measured interaction was 139.652 seconds. Four actual model calls in the final revision/re-audit trace validated structurally. Desktop and 390-pixel mobile views, exports and unrelated-account denial passed. This is a small development fixture, not held-out model accuracy or a performance benchmark.

Evidence in `phase05_evidence/`:

- `browser-evidence.json`, `actual-model-trace.json`, `browser-pass.txt`: approved exact version, human decisions, snapshots and original model outputs.
- `approved-export.json`, `approved-export.md`, `approved-export.docx`: final exports fetched again through the authenticated API after presentation refinements; no new inference.
- `approved-desktop.png`, `approved-mobile.png`, `revision-diff.png`: observed browser layouts from the successful journey.
- `initial-live-review-block.json`, `initial-browser-review-block.txt`: earlier run correctly blocked approval when the test had accepted only the carried issue and omitted the current Critic uncertainty. The UI now explains that blocker; the successful test explicitly reviews every unresolved issue.

## Regression and document checks

The full backend suite initially produced **79 passed, 1 failed in 462.61 seconds**. The failure exposed a SQLAlchemy SQLite reflection limitation: inline references added with `ALTER TABLE` have `ON DELETE RESTRICT` in native `PRAGMA foreign_key_list`, but the library's SQL parser omitted that option. The drift test now compares native options rather than weakening the schema assertion. No database constraint was removed.

After that correction and final report changes, **22 foundation/review checks passed in 84.87 seconds**. They cover fresh/repeated migrations, schema drift, exact-version and duplicate approval, unauthorized/revoked representatives, concurrent new-version/approval transactions, immutable original bytes, actual local indexing with scripted audit/writer responses, re-audit/carry-forward, private export denial, changed-profile snapshots, fabricated edits and independent-Critic uncertainty. Provider outputs in these regression tests are scripted and distinct from the live trace above. Final strict TypeScript/Vite production build passed.

DOCX exports were reopened structurally and rendered for visual inspection. The packaged LibreOffice renderer was attempted but LibreOffice is absent on this Windows host. Installed Microsoft Word rendered the final export read-only to PDF; bundled Poppler produced three page images, all inspected. The initial title border and verbose profile JSON were replaced with a plain title and readable profile entries. QA intermediates remain under ignored `logs/v3-phase05/docx-final`. Word reported an RPC error while quitting after the final successful export; the PDF remained readable, all pages rasterized and no Word process remained.

## Local upgrade and use

Normal `.runtime-v3` was backed up with SQLite's backup API and migrated from `0004_audits` to additive `0005_reviews`. Counts for every existing table were unchanged, foreign-key checks passed, and 11 users, 11 organizations and 9 contracts remained. This normal runtime has no uploaded source records; the verification source files live separately in the isolated fixture. Cloud remains disabled. See `phase05_evidence/normal-migration.json`.

Start the existing API, worker and frontend using `scripts/dev_v3.ps1` or the separate `scripts/start_v3.ps1 -Service api|worker|frontend` launchers. Open an active contract, upload/select sources and complete an audit, then use **Review, revisions and approval**. Each party must assign its own approver. Local-only operation can use the verified fallback candidates; normal Groq use still requires every existing consent gate documented in `PHASE_04_AUDITS.md`.

Reproduction of this exact browser run requires its fresh pre-review fictional fixture; it mutates that fixture and is not a rerunnable test against an already-approved version. `scripts/verify_phase05_exports.py` safely rechecks the completed fixture without another model call. Runtime databases, credentials and source archives are ignored and are not copied into evidence.

## Remaining boundaries

Granite has successful offline clause pilots, but the full offline revision/approval/chat lifecycle is still Phase 07 work. Llama 8B passed development quality checks but misses the speed target; avatar integration is Phase 06. Five-model lifecycle, hotel end-to-end coverage, held-out evaluation and release acceptance remain later gates. The development revision flow cannot establish general contract quality or automatic legal correctness.
