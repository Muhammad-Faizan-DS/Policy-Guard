# At-Risk Students Agent (SSA)

The **At-Risk Students** section is a separate module inside PolicyGuard AI. All existing compliance, contract, audit, review, and chat features remain unchanged.

## What is built

- **Database & migration** (`backend/migrations/versions/0008_at_risk_students.py`): adds `ar_configs`, `ar_runs`, and `ar_cases` tables without touching compliance tables.
- **Fixed rules engine** (`backend/app/at_risk/rules.py`): decides who is at risk, for which reason (`behaviour`, `attendance`, `cgpa`), and at which risk level (`high`, `medium`, `low` — labels editable in Settings). The AI model never decides risk.
- **Read-only portal adapters** (`backend/app/at_risk/portal.py`):
  - `FixturePortal` (default): serves 60 made-up students from `data/at_risk_fixture/students.json` with `@students.example.test` addresses.
  - `SsaPortal`: gated behind `portal.permission_confirmed = true` and environment passwords; ready to implement once the portal URL, page screenshots, and university permission are confirmed.
- **Local Ollama drafting** (`backend/app/at_risk/drafting.py`): drafts plain-text emails locally using allow-listed Ollama models so student data never leaves the machine. Every model draft is validated (student first name present, required figures present, no invented numbers/links/addresses) and falls back to the editable template if Ollama is unavailable or output fails validation.
- **Per-reason email delivery** (`backend/app/at_risk/mailer.py`):
  - `outbox` mode (default): writes `.eml` files to `.runtime-v3/at_risk_outbox/<reason>/` for safe testing.
  - `smtp` mode: sends via SMTP from the account matching each reason (`behaviour`, `attendance`, `cgpa`), with an optional test redirect address.
- **Background worker & daily schedule** (`backend/app/at_risk/service.py`, `backend/app/worker.py`): executes `at_risk.run` jobs on the existing leased SQLite queue, supports manual triggers, daily-message triggers, and an optional daily clock schedule.
- **React UI** (`frontend/src/AtRiskStudents.tsx`): four screens under **Workspace → At-risk students**:
  1. **At-risk list** — run manually or from today's message, inspect Madam's report and flagged issues, filter by reason and risk level.
  2. **Draft review** — approve & send, edit subject/body/note, or reject each draft.
  3. **Sent history** — full delivery, skip, failure, and rejection log.
  4. **Settings** — thresholds, level names, templates, guidance, schedule, accounts, review vs automatic mode, cool-down days, portal mode, and local model.

## Running locally

```powershell
# 1. Apply migrations (includes 0008_at_risk_students)
.\.venv-v3\Scripts\python.exe -m backend.app.manage migrate

# 2. Seed local development accounts (first time only)
$env:PG_DEV_MODE = "true"
.\.venv-v3\Scripts\python.exe -m backend.app.manage seed

# 3. Start API, worker, and frontend
.\scripts\dev_v3.ps1 -Development
```

Sign in on `http://127.0.0.1:5173` and open **At-risk students** in the left sidebar.

## Passwords and secrets

Never commit passwords or real student data. Portal and SMTP passwords are read only from environment variables or your local gitignored `.env` file:

- `PG_AR_BEHAVIOUR_PORTAL_PASSWORD`, `PG_AR_BEHAVIOUR_SMTP_PASSWORD`
- `PG_AR_ATTENDANCE_PORTAL_PASSWORD`, `PG_AR_ATTENDANCE_SMTP_PASSWORD`
- `PG_AR_CGPA_PORTAL_PASSWORD`, `PG_AR_CGPA_SMTP_PASSWORD`

## Acceptance checks (60 made-up students)

Verified by `backend/tests/test_at_risk.py`:

- [x] Every at-risk student in the 60-student test data is found (11 students / 13 reason cases), and no one else
- [x] Each has the exact expected reason and risk level
- [x] Each email uses the matching account, student address, and only that student's own figures
- [x] Nothing is sent without approval while review mode is on
- [x] Running a check twice sends no duplicates (respects open drafts and cool-down window)
- [x] Failed portal login and missing/unclear student values appear in Madam's report and are never emailed

## Open questions for Madam (before connecting the real SSA portal)

1. What is the SSA portal link, and can we see screenshots of the student pages?
2. What are the exact attendance and CGPA limits, and what counts as a behaviour problem?
3. What is the name of the third risk level, and how is each level decided?
4. How does the daily at-risk message arrive, and at what time?
5. Should a student with multiple reasons receive one email per reason (current default) or one combined email?
6. How many days before the same student can be emailed again for the same reason (current default: 7)?
7. Does she want to start in review mode (current default) or automatic sending?
