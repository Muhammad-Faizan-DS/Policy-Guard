# SSA Outreach

A single-advisor demo for identifying students who may need support, reviewing individual emails and tracking daily outreach. The app uses a fictional 60-student class and simulated mailboxes. **No messages leave the app.** Use only synthetic data. Local development uses SQLite with no authentication. The Vercel demo uses a password and PostgreSQL.

## Start locally

Use Python 3.13, uv, Node 22.12+ or 24, npm and Make. From the repository root on Linux or macOS, run

```sh
make setup
make run
```

Open http://127.0.0.1:8765 locally. FastAPI serves the built React interface and starts the queue worker. To use hot reload, leave that process running and run `cd frontend && npm run dev` in a second terminal. Run `make build` to refresh the compiled UI.

The first startup queues a check automatically. The default database is `.runtime/ssa.sqlite`. Set `SSA_DB` to a new file path before startup to try a clean demo without erasing previous decisions.

## Deploy the demo to Vercel

The repository root contains the FastAPI entrypoint `app.py` and `vercel.json`. One Vercel Function serves the compiled React app and the API on the same origin. `.python-version` selects Python 3.13. Vercel installs Python requirements and runs the frontend build with the npm lockfile.

1. In the Vercel project, set Root Directory to the **repository root**, select **FastAPI**, and clear any old install, build and output overrides. Use Node 24.x. There is no separate frontend project.
2. Connect a dedicated PostgreSQL database, for example Neon through the Vercel Marketplace. Use a pooled connection string with TLS. The database role needs permission to create the `ssa_outreach` schema and its tables. Use an isolated database or branch for previews.
3. Set the following server variables in Vercel Project Settings. Keep secrets out of Git and frontend variables. Generate a different random value for each secret, for example by running `openssl rand -hex 32` twice.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection URI. The app also accepts `POSTGRES_URL` if `DATABASE_URL` is absent. |
| `SSA_PASSWORD` | Shared demo login password, at least 16 ASCII characters. The username is `advisor`. |
| `CRON_SECRET` | Separate random secret of at least 16 characters. Vercel sends it as a bearer token on production cron invocations. |

4. Commit and push the complete SSA rebuild with these files to the connected repository. Deploy the updated commit. Redeploy after changing environment variables. Vercel builds can succeed without secrets, but the hosted app refuses to serve requests with missing required configuration.
5. Open the deployment over HTTPS and sign in as `advisor`. The first authorized API request creates the schema and checks the fictional roster. On an empty database expect 11 students and 13 pending drafts. Approve a draft, reload, and run another check to verify persistence and repeat suppression.

The hosted mode in `app.py` completes manual checks within the request. It uses PostgreSQL transactions and a shared write lock across function instances. The app never falls back to ephemeral storage. It starts with new test data and does not upload your local SQLite database. Use only fictional data. A shared demo password is insufficient for university records.

In **Settings**, enable the daily check to use the production Vercel cron. It invokes `/api/cron` daily at 08:00 UTC. On Hobby it can run anywhere in that hour. Repeated invocations for the same UTC day are deduplicated. Hosted drafting uses templates. Custom times and local Ollama remain available when running locally.

For a linked project, use `vercel build --prod` to check the build without publishing. To exercise hosted mode locally with a disposable PostgreSQL database, set the three variables above in the shell and run `.venv/bin/python -m uvicorn app:app --port 8765` after `make setup`. Run `make test` with `SSA_TEST_DATABASE_URL` pointing to an **empty disposable** PostgreSQL database to include the hosted integration test. It creates test tables and leaves them available for inspection. Without this variable the PostgreSQL test is skipped.

## Try the workflow

1. **At-risk students** shows 11 students in 13 cases. Sara Iqbal and Eman Tariq each qualify for two reasons. Filter by reason and level, or search by name or ID.
2. **Draft review** lists the latest check's pending messages. Edit and save, approve and send, or reject. The recipient and sender come from the test record and reason. Check your edits for accuracy and privacy. The app checks for other students' full names, IDs and emails, but cannot verify every free-text edit.
3. **Sent history** is the local delivery record. Run another check. The same student and reason are skipped for seven days after sending or rejection. Only the latest check accepts decisions. Saved edits carry forward when the record and rule still match.
4. **Reports** is Madam's local inbox. Each check has a report updated as decisions arrive. Student counts are distinct, case counts include multiple reasons, and skipped counts include invalid records, repeat suppressions and rejections. Failed checks have an explanation.
5. **Settings** lets you change rules, sender accounts, action templates, review mode, schedule and repeat window. All accounts must end in `@example.test`. Review mode is the default. Automatic delivery is optional and stays in the demo mailbox.
6. Under **Local drafting & demo tests**, simulate a login failure, read failure or missing attendance. Save settings, run a check and inspect Reports. Select None and rerun to restore normal operation.

## Reports and course rosters

Choose **Reports** and select a class check from the dropdown or history. The charts count risk cases by reason and level using that check’s saved records. A student with multiple reasons contributes one case per reason and counts once in the at-risk student total. **Download PDF** saves the selected report with its totals, charts, timestamp and check notes. Reports with incomplete records can include student IDs in their notes. Keep downloads private.

Open **My courses** to explore the six editable **Sample courses**, then switch to **Your courses** to start with a blank list. Use **Add course** to enter a subject and course code, choose students from the 60 fictional records and save. New subjects appear in Your courses. Once you have added a subject, this list opens by default. Use **Edit course** to change the name, code or membership.

Open a subject and search the roster by name, ID or email. Filter by risk reason, then expand a student to see their other subjects in the same list and review any current drafts. Attendance, CGPA, incidents and risk indicators come from the demo class, shared across subjects. Enrollment edits only affect course views. They do not change the portal, daily checks, email eligibility or historical reports.

## Send several drafts or automate delivery

In **At-risk students** or **Draft review**, choose **Send all** to preview every pending draft across all pages. Searching or filtering changes the button to **Send filtered**. Expand a name to read its email, check the draft and student counts, then confirm **Approve & send**. Each recipient gets a separate message per reason. Already sent, rejected and skipped cases are excluded. If a draft changes during review, the entire batch is cancelled. Refresh and review again.

Under **Settings → Delivery mode**, select one option, save settings and confirm before enabling automatic delivery.

| Mode | When a message is eligible |
| --- | --- |
| Review before sending | An advisor approves a draft or confirms a batch. |
| Send weekly | The scheduled check on the chosen UTC weekday finds an outstanding risk. Manual checks and other days only prepare drafts. |
| Send when a risk level is reached | A manual or scheduled check finds a risk meeting the minimum for that reason. Medium includes High. Select Review only to exclude a reason. The numeric rules below the controls define these levels. |
| Send new cases on every check | A new case appears without a pending draft. Existing drafts stay in review. |

Weekly and risk-based delivery include matching unedited pending drafts. Saved edits still need approval. Both modes require a daily check time and use 08:00 UTC on Vercel. The app checks risk when it reads the roster, so changes between checks wait for the next run. A continuing risk may qualify again after the repeat window. The default seven-day window is 168 hours from the last send or rejection. An early weekly run inside that window skips that case. Simulated login or read failures stop outreach. A validation or model warning holds the run for review.

## Provisional examples

| Reason | High | Medium | Low |
| --- | --- | --- | --- |
| Attendance | below 60% | 60 to below 70% | 70 to below 75% |
| CGPA out of 4 | below 1.5 | 1.5 to below 1.8 | 1.8 to below 2 |
| Documented conduct incidents | 3 or more | 2 | 1 |

The most severe matching level wins within each reason. Every matching reason produces a separate case. Review is on by default. Daily scheduling is off initially. For local scheduling, choose a UTC time and leave the worker running. It checks once per UTC day at or after the selected time. There is no inbound notification integration.

## Implementation

- `ssa/outreach.py` supplies the test portal, three role-specific reads, validation, fixed rules and composition. All reads must succeed and agree before delivery. Invalid or ambiguous records are flagged and excluded.
- Templates work offline. Optionally run Ollama locally with a preinstalled model supporting JSON schema, then enable it in Settings. The default tag is `llama3.2:3b`. Only the reason and approved wording schema go to the loopback API on port 11434. The model composes a constrained letter per reason per check. The server inserts the individual name, facts, required level, action and team. Invalid responses fall back to a template with a review warning.
- `ssa/store.py` manages database jobs, decision checks, local delivery and reports. A single write transaction protects each check or approval. Interrupted checks remain queued. This design assumes local delivery with no external side effects.
- `ssa/api.py` provides the FastAPI endpoints and worker lifecycle. `frontend/src` contains the React screens.

## Verify

```sh
make test
CHROMIUM=/usr/bin/chromium make browser
```

Use your installed Chromium executable for the second command, or install Playwright Chromium with `cd frontend && npx playwright install chromium` and run `make browser` from the root. Tests use separate temporary databases. The backend suite compares the complete roster against a fixed answer key. The browser check exercises review, reporting, reruns and a narrow viewport.

## Before university use

Obtain written permission, the official read-only portal interface and field definitions, and approved sending accounts. Confirm behaviour criteria, thresholds, level names, timing, repeat window, separate emails and review policy with Madam. Implement and test authentication, access control, secret management, retention and the approved portal and mail adapters before using any real records. External delivery requires an idempotent outbox with failure reconciliation and reporting. Never commit credentials, student data or local databases.
