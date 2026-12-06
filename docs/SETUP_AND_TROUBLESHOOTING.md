# Local setup and troubleshooting

PolicyGuard v3 is a local academic prototype. Use Windows PowerShell from the repository root. The tested host uses Python 3.13, Node.js 22.x/npm, Ollama and the locked dependencies. Keep `.env`, `.runtime-v3`, model weights and `logs/` local; they are ignored by Git.

## Fresh setup

1. On a fresh checkout, copy `.env.example` to `.env`. If `.env` already exists, keep it. Defaults keep cloud inference disabled. For an explicitly authorized hybrid run, enter the Groq key only in local `.env`, set `PG_CLOUD_ENABLED=true`, and set `GROQ_FREE_PLAN_CONFIRMED=true` after checking the account in Groq Console. The app also enforces organization, party and document permissions. Set `PG_OFFLINE=true` for the local-only profile.
2. Install the backend lock in a local virtual environment and frontend lock:

```powershell
py -3.13 -m venv .venv-v3
.\.venv-v3\Scripts\python.exe -m pip install -r backend\requirements.lock
.\.venv-v3\Scripts\python.exe -m pip check
Push-Location frontend
npm.cmd ci
Pop-Location
```

3. Check `OLLAMA_BASE_URL=http://127.0.0.1:11434`, start Ollama, and install the exact models required by the chosen profile as listed in [model inventory](MODEL_INVENTORY.md). The offline profile needs Phi-3 Mini and Granite 3.3 2B as well as Qwen, Gemma and Llama. Model downloads are large and are not part of the project bundle.
4. Prepare MiniLM for document indexing and search. On first setup this downloads the pinned embedding archive and verifies its checksum. Later runs verify the installed files.

```powershell
.\.venv-v3\Scripts\python.exe scripts\prepare_embeddings.py
```

5. Migrate the database and create fictional demo accounts. The upgrade command backs up an existing database first.

```powershell
.\.venv-v3\Scripts\python.exe scripts\upgrade_v3.py
$env:PG_DEV_MODE = 'true'
.\.venv-v3\Scripts\python.exe -m backend.app.manage seed-demo
```

The seed command prints the path to the generated login passwords. By default these are in `.runtime-v3/demo-accounts.json`. The diagnostic operator token is in `.runtime-v3/development.json`. Both files are private to the installation.

## Start and build

```powershell
npm.cmd --prefix frontend run build
.\scripts\dev_v3.ps1 -Development
```

Open `http://127.0.0.1:5173`. The supervisor starts API, one worker and Vite, waits for the API database/worker health plus the page, and stops only the processes it created when Enter is pressed. API documentation is at `http://127.0.0.1:8765/docs` while the API is running. Stop anything already using ports 8765 or 5173 yourself before launch.

## Common issues

| Symptom | Check |
| --- | --- |
| Startup says migration required | Run `scripts/upgrade_v3.py` with the same `.env` and `PG_DATA_DIR` used by the app. Existing DBs are backed up first. |
| Database or worker is not ready | Check the launcher's `logs/v3-launcher-*` output, file permissions and whether another worker already owns the runtime lock. |
| Provider is missing/degraded | Check Ollama at `127.0.0.1:11434`, exact model tags, free disk and model inventory. Model listing alone does not prove generation works. |
| Groq call is blocked | Cloud defaults off. Check Free confirmation, key presence locally, model availability and the account-specific rate limits in Groq Console. No paid fallback is configured. |
| Unexpected account/data state | Stop services and inspect the configured `PG_DATA_DIR`; this app does not silently reset it. Make a database backup before manual maintenance. |
| Port conflict | The launcher intentionally exits without killing an unrelated process. Identify the listener and stop it yourself, then retry. |

For actual command/evaluation outcomes and remaining release gates, see [release status](RELEASE_STATUS.md), [evaluation report](EVALUATION_REPORT.md), and [offline runbook](OFFLINE_RUNBOOK.md).
