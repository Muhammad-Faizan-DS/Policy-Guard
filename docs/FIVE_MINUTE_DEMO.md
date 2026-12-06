# Five-minute local demo

After [setup](SETUP_AND_TROUBLESHOOTING.md), double-click `present_policyguard.bat` in the project folder. The local Chrome sign-in page shows the email and password for Demo Cedar School and Demo Blue Bus. Choose **Fill form → Sign in** under the account you want, or use **Copy** beside either value. Sign out to return to the two cards. Closing the presentation window stops the services started by the launcher.

If the project is already running, open its local sign-in page, choose **Show demo logins**, and select `.runtime-v3/demo-accounts.json` from the project folder. This file stays on your laptop. Model cold starts can make this walkthrough exceed five minutes.

| Time | Show |
| --- | --- |
| 0:00–0:40 | Sign in to the Demo Cedar School account. Point out the local-only fictional workspace and the separate Blue Bus / Garden Hotel organizations. |
| 0:40–1:25 | Create a fresh school transport agreement and invite Demo Blue Bus. Accept the invitation from the provider account. Assign an approver for each party and show the separate agreement IDs. |
| 1:25–2:20 | Upload the provider's shared breakdown-log policy, the school's shared 30-minute replacement-bus policy and a draft promising 60 minutes. Select all three for the audit. Open the deadline finding and its source citations. |
| 2:20–3:05 | Record a human decision and request a proposed revision. Inspect the immutable before/after wording and re-audit the new version. |
| 3:05–3:45 | Sign in as the other party and approve the exact version. Return to the first party and show the second approval and version snapshot. |
| 3:45–4:20 | Ask a question answerable from cited contract evidence, then ask for an absent operational fact and show the system's abstention/review response. |
| 4:20–5:00 | Show the authorized export, then try the unrelated demo account and the separate hotel agreement. Finish with the release status and measured limits. |

For a five-minute presentation, prepare a completed fictional run first. The live model steps take longer than the presentation slots on the target laptop. Show the stored job events, exact-version approvals and downloaded artifact in the UI. The comparison scores and limitations are in [the evaluation report](EVALUATION_REPORT.md).

The two-policy hybrid demonstration took 11 minutes 23 seconds of browser interaction on the test laptop. To reproduce it on a fresh fictional database with the authorized hybrid profile, use the project root and local Groq Free settings. The fixture signs in as each party to upload its own policy and checks that both policies accompany the approved export. [Recorded model runs](phase08_evidence/hybrid-lifecycle.json)

```powershell
.\.venv-v3\Scripts\python.exe scripts/prepare_phase06_smoke.py
Push-Location frontend
$env:PG_E2E_PHASE06='true'
$env:PG_E2E_BOTH_POLICIES='true'
try {
    node ./node_modules/playwright/cli.js test
    if ($LASTEXITCODE) { throw 'Hybrid demo failed' }
} finally {
    Remove-Item Env:PG_E2E_PHASE06, Env:PG_E2E_BOTH_POLICIES
    Pop-Location
}
.\.venv-v3\Scripts\python.exe scripts/verify_phase06_evidence.py
```
