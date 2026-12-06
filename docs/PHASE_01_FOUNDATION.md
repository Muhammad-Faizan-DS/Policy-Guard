# PolicyGuard v3 — Phase 01 foundation

This is the new **00–08** sequence. The old `PHASE_1_FOUNDATION.md` describes preserved legacy work. Use this document for the new React/FastAPI application. Authentication and business routes start in Phase 02; audit inference starts in Phase 04. Phase 00 quality/provider blockers are unchanged.

## Install on Windows

Run from `C:\Users\hafiz\OneDrive\Desktop\gen ai\compliance-audit-agent`. Tested runtime: Python 3.13.3, Node 22.19.0, npm 10.9.3. Use Node 22.12+ within the 22.x line. Installation needs network access; normal record/queue operation does not require a provider or Docker.

```powershell
py -3.13 -m venv .venv-v3
.\.venv-v3\Scripts\python.exe -m pip install -r backend/requirements.lock
.\.venv-v3\Scripts\python.exe -m pip check
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

`backend/requirements.in` records exact direct versions; `requirements.lock` pins the complete resolved Python environment for Windows/Python 3.13. `frontend/package-lock.json` locks the npm dependency tree, including integrity hashes. Re-resolve deliberately when upgrading; never replace the legacy `venv` or requirements. No model downloads occur during this setup.

## Migrate and seed explicitly

```powershell
# Optional: choose a local, non-synced disk directory. Use the same value in every terminal.
# $env:PG_DATA_DIR = 'C:\PolicyGuard-local'
.\.venv-v3\Scripts\python.exe -m backend.app.manage migrate
$env:PG_DEV_MODE = 'true'
.\.venv-v3\Scripts\python.exe -m backend.app.manage seed
```

The default data directory is `.runtime-v3` in this repository. `records.sqlite3` is separate from every legacy database. A local directory outside OneDrive is preferable for SQLite; UNC network paths are rejected. Re-running migrations and seeding is safe. API startup never creates application tables or silently migrates them.

The seed creates three **fictional** organizations/admins (school, transport, hotel), version-one profiles, demo offices and one school/transport contract shell with a stable avatar ID. It creates no audit results, uploaded sources, government verification or approvals. Unique identifiers prevent duplicate fixtures.

Local development credentials are generated randomly in `<PG_DATA_DIR>/development.json`, which is ignored by Git. Passwords are stored in the database as salted PBKDF2-SHA256 hashes with 600,000 iterations. The plaintext file exists only for local development. User login is **not implemented** in this phase. The file's `operator_token` enables only synthetic queue diagnostics; copy it into the status page's password field. It stays in tab memory and is sent in an HTTP header, never a URL or browser storage. Keep the file private to your Windows account; do not deploy or share it. Repeated seed runs preserve it. `PG_DEV_TOKEN` can override the token for isolated tests; use at least 32 characters.

## Start and stop

Open three PowerShell terminals in the repository:

```powershell
# Terminal 1: API on loopback :8765
.\scripts\start_v3.ps1 -Service api -Development

# Terminal 2: one worker
.\scripts\start_v3.ps1 -Service worker -Development

# Terminal 3: React on loopback :5173
.\scripts\start_v3.ps1 -Service frontend
```

Open [the local status screen](http://127.0.0.1:5173). Stop each foreground command with Ctrl+C. A graceful worker exit releases unfinished leases; a forced termination recovers after the lease expires (15 seconds by default). The worker remains idle if there are no jobs.

The optional supervisor starts those same three processes with private logs:

```powershell
.\scripts\dev_v3.ps1 -Development
```

It checks for occupied ports and missing dependencies, waits for actual database/worker/frontend readiness and cleans up its own children on startup failure. Press Enter in its terminal to stop those processes. It does not stop unrelated services. Provider degradation is expected and does not fail startup. Close the browser tab when finished. No auto-reload API process is used, keeping one API and one worker.

Without `-Development`/`PG_DEV_MODE=true`, health is available but development jobs return 403. The new API exposes no unauthenticated business CRUD. Host checks, same-origin development proxying and origin/token validation guard the diagnostic routes; they do not replace Phase 02 organization authorization. Do not expose this foundation on a public interface.

## Configuration and real readiness

The backend reads the existing repository `.env` without interpolation; explicit process environment values take precedence. This phase does not edit `.env`. Provider credentials are backend-only and never use a `VITE_` variable.

| Setting | Default / meaning |
| --- | --- |
| `PG_DATA_DIR` | Local `.runtime-v3`; contains the SQLite database and local seed credentials |
| `PG_DEV_MODE` | `false`; enables guarded synthetic diagnostics only |
| `PG_DEV_TOKEN` | Optional operator token; otherwise loaded from local seed credentials in development mode |
| `PG_LEASE_SECONDS` | `15`, bounded 3–300; recovery delay after a crash |
| `PG_POLL_SECONDS` | `0.25`, bounded 0.05–5; worker/event polling interval |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434`; loopback HTTP only |
| `PG_OFFLINE` | `false`; selects offline model inventory and blocks cloud eligibility |
| `PG_CLOUD_ENABLED` | `false`; informational configuration only in this phase |
| `GROQ_API_KEY` / `GROQ_FREE_PLAN_CONFIRMED` | Backend-only configuration; no cloud request is implemented |

`GET /api/health/live` verifies API liveness. `GET /api/health/ready` reports database migration state, a current worker lease and the actual local Ollama catalog. It makes no generation calls and no Groq requests. Missing providers produce `degraded` while migrated records/jobs remain accessible. A missing migration produces 503/`blocked`; liveness still works. Installed weights are **installed_unverified**, never proof of model quality or billing eligibility. Overall readiness remains degraded because inference is not implemented. Provider-read timeouts are bounded. Invalid configuration errors omit input values and credentials.

The frontend polls health with cleanup, displays API/network failures, and marks old readings stale. Vite proxies `/api` to loopback :8765, so browser requests remain same-origin. A production frontend bundle is built, but production hosting/authentication is not a Phase 01 deliverable. `npm run preview` uses port 4173 and the same proxy for local bundle inspection.

## Persistence and queue behavior

- Explicit Alembic revision `0001_foundation` covers identity, companies, contracts/versions, sources, review, approvals, jobs/events, model provenance, chat and cache records. Foreign keys are enabled on every connection; named uniqueness/check constraints guard structural invariants. Composite approval-request keys prevent mixing a party/version from another contract. Record-level permissions and full lifecycle invariants remain later work.
- Migrations enable SQLite WAL. Writers use short `BEGIN IMMEDIATE` transactions; expensive work, sleeps and provider requests stay outside them. A persisted global worker lease allows only one active worker. Job claims/heartbeats check owner and lease expiry after acquiring the write lock.
- The only executable handler is `demo.counter`. Its effect (running sum), checkpoint, progress and event are committed together. Completed steps survive a crash. Unknown handlers fail explicitly; there is no placeholder inference adapter.
- A scoped idempotency key plus payload hash returns the same job for repeats and 409 for conflicting payloads. Cancellation is immediate for queued jobs and observed at the next bounded step for running jobs. Retryable failures persist bounded backoff; expired leases preserve checkpoints and consume an attempt. Default maximum: three attempts. Exhaustion becomes a visible failure.
- This atomic-effect guarantee applies to the local counter fixture. Future remote inference has at-least-once execution hazards and needs provider/stage-specific reconciliation; Phase 01 does not claim exactly-once network calls.
- SSE events have database-assigned persistent IDs. `Last-Event-ID` or `?after=` resumes strictly after the cursor. Fetch streaming supports the token header, bounded reconnection and `AbortController` cleanup. Database sessions are closed between batches. Terminal streams drain persisted events and close. A heartbeat keeps idle connections active. The browser offers “Open” by job ID after reload; no token is stored persistently.

## Verification

```powershell
.\.venv-v3\Scripts\python.exe -m pytest backend/tests -q
.\.venv-v3\Scripts\python.exe scripts/smoke_v3.py
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

The smoke test migrates an empty isolated directory twice, seeds twice, starts a real HTTP API and worker, disconnects an SSE client, kills the worker after completed progress, starts another worker, reconnects from the saved event ID and verifies 12 checkpoints, sum 78, one completion and duplicate-submit idempotency. It terminates only its own subprocesses. Synthetic databases and logs remain under ignored `logs/v3-phase01`; no legacy data is used or deleted.

Unit/integration coverage includes concurrent duplicate submissions/worker acquisition, FK and uniqueness failures, schema drift, fencing after a crash, cancellation, backoff/exhaustion, missing-provider behavior, credential redaction and protected/reconnected event access. A Starlette warning currently deprecates its `httpx` TestClient compatibility; tests and real HTTP smoke use the pinned compatible versions. That warning is not a live-provider check.

See [the current acceptance ledger](ACCEPTANCE.md) and [project state](PROJECT_STATE.md) for the final measured status. Architecture references for implementation details: [SQLAlchemy SQLite transaction behavior](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html), [Alembic migrations](https://alembic.sqlalchemy.org/en/latest/tutorial.html), and [Vite setup](https://vite.dev/guide/).
