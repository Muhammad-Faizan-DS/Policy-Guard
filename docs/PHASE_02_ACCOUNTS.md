# Phase 02 — accounts, profiles and individual contracts

Implemented and checked on the target Windows laptop, 30 October 2026. This is a phase checkpoint, not full-system release acceptance.

## Working behavior

The React workspace now signs in through `/api/v1/auth/login`, restores an expiring session through `auth/me` and revokes it through `auth/logout`. Random session tokens are stored only as SHA-256 hashes in SQLite; passwords use salted PBKDF2-SHA256 with 600,000 iterations. Cookies are HTTP-only, SameSite Strict and scoped to `/api`. Mutations require a session-bound CSRF header. Origins are limited to configured loopback development addresses. `PG_SECURE_COOKIE=false` is the documented local HTTP exception; use true for HTTPS. Sessions expire after 12 hours by default (`PG_SESSION_HOURS`). Login throttling is process-local: 30 attempts per five minutes. This remains a loopback prototype, not a publicly deployed identity service.

Company profiles create immutable versions with optimistic concurrency checks. Official identity/contact fields are separate from administrator-only internal notes. Employees have shared official contacts and restricted personal fields; counterparties never receive those restricted fields. Offices, memberships, role changes and revocation are available through real endpoints and screens. Revocation removes contract assignments, so restoring membership does not silently restore approval authority. The final administrator cannot revoke/demote themselves without another administrator.

Every agreement has its own server-generated contract and avatar IDs. Organization administrators can manage their own party; reviewers/viewers need explicit contract assignments. Contract creation invites the counterparty. Both parties must accept before detailed counterpart profiles are shared. An administrator cannot assign approvers for the other organization, and viewer membership cannot become approval authority through an assignment. Organization and per-party contract cloud consent default off; both party consents are needed for the contract flag. Document permission enforcement belongs to the following source/router phases.

Registration evidence is private to the owning organization's administrators. Uploads accept bounded TXT/PDF/PNG/JPEG evidence, reject traversal/type mismatch/over-size input, preserve original bytes and hashes, deduplicate identical evidence and check integrity before downloads. These are stored evidence files, not parsed/audited source documents. Manual review changes `pending_review` to `evidence_reviewed`; it never establishes government verification. Approved-version snapshots have the Phase 01 table structure; actual approval/snapshot behavior remains Phase 05 work.

## Run locally

From the repository in PowerShell:

```powershell
.\.venv-v3\Scripts\python.exe scripts/upgrade_v3.py
$env:PG_DEV_MODE = 'true'
.\.venv-v3\Scripts\python.exe -m backend.app.manage seed-demo
.\scripts\dev_v3.ps1 -Development
```

The upgrade script makes a SQLite-consistent backup of an existing database before applying the latest migration (`0002_parties` at this phase checkpoint; `0003_sources` after Phase 03). Existing tables, credentials and records are preserved. Fictional demo account passwords are in ignored `.runtime-v3/demo-accounts.json`; never paste them into chat or commit them. Existing three-account credentials remain unchanged in `development.json`. Open `http://127.0.0.1:5173` and sign in with a listed account.

The seed contains all seven school service categories, a second separate transport agreement, hotel cleaning, both-party administrators and `demo-unrelated@example.test` with no contract access. Each generated provider has a fictional official profile and private employee details. Seed reruns preserve user edits, passwords and stable avatar IDs.

## Verification

- `python -m pytest backend/tests -q`: **27 passed**, 175.98 seconds; one pre-existing Starlette/httpx deprecation warning. Uses real SQLite migrations and HTTP route handlers with isolated fictional databases; no inference mocks are used for these account checks.
- `npm run build`: TypeScript and Vite production build passed.
- Real Edge browser: **1 journey passed**, 9.8 seconds of test time / 21 seconds including startup. Checks login/logout, shared/private profile editing, employee entry, registration upload/manual review, new contract invitation, other-party acceptance, partner privacy, unrelated account isolation and a 390px viewport without horizontal overflow. Saved under `logs/v3-phase02/`.
- The built-in browser tool could not initialize (missing kernel-assets path). Installed a pinned Playwright runner and used the already-installed Edge browser as documented by [Playwright](https://playwright.dev/docs/browsers#google-chrome--microsoft-edge). No browser binary was downloaded. The first browser run stopped on a test locator mismatch; the corrected accessible combobox locator passed on a fresh isolated database.

To reproduce browser checks, first run `python scripts/prepare_phase02_smoke.py`, then `npm run test:e2e` from `frontend`. This creates a new fictional database under ignored logs and never resets existing app accounts. The extended runner starts/stops its own API, worker and frontend; their ports must be free. The Phase 03 source journey additionally requires `python scripts/prepare_embeddings.py` setup.

Remaining release work: source ingestion/retrieval, production model adapters and coverage, decisions/revisions/approval snapshots/exports, cited chat, performance/offline lifecycle and final evaluation. Passing this phase does not establish those behaviors.
