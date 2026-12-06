# Running PolicyGuard offline

Use the project’s pinned Python environment and frontend dependencies. Before disconnecting, install Ollama, the local MiniLM ONNX model and tokenizer, and the five generation weights below. The setup and previously checked model digests are in the [offline candidate verification](OFFLINE_VERIFICATION.md).

| Role | Local weight |
| --- | --- |
| Extract policy requirements | `qwen2.5:3b` |
| Audit clauses | `phi3:mini` |
| Independently critique | `gemma3:4b` |
| Draft a revision | `granite3.3:2b` |
| Answer cited questions | `llama3.1:8b` |

From the repository root, check installed generation weights with `ollama list`. Run `.\.venv-v3\Scripts\python.exe scripts/prepare_embeddings.py` while connected to install or verify the MiniLM files under `.runtime-v3/models/all-MiniLM-L6-v2/onnx`. The provider status screen names missing weights. A failed job records its reason and can be resumed after the missing dependency is available.

## Use the application

```powershell
$env:PG_OFFLINE='true'
$env:PG_CLOUD_ENABLED='false'
.\scripts\dev_v3.ps1 -Development
```

Open the local frontend, sign in as each party, and upload shared sources. Create an audit version, review a finding, request a revision, adopt it, review the new version and approve with each authorized account. Open chat on the approved version, inspect a citation, then download the DOCX. The development launcher runs in the foreground. For a machine-wide disconnection test, disconnect external networking locally before launching and keep localhost available for Ollama and the frontend.

## Reproduce the fictional lifecycle check

Start Ollama and close other PolicyGuard services on ports 5173 and 8765. The fixture creates its own database and fictional accounts under ignored logs. Run in PowerShell from the repository root.

```powershell
.\.venv-v3\Scripts\python.exe scripts/prepare_phase06_smoke.py --offline
Push-Location frontend
$env:PG_E2E_PHASE07='true'
try {
    node ./node_modules/playwright/cli.js test
    if ($LASTEXITCODE) { throw 'Offline browser journey failed' }
} finally {
    Remove-Item Env:PG_E2E_PHASE07
    Pop-Location
}
.\.venv-v3\Scripts\python.exe scripts/verify_phase06_evidence.py --offline
```

This profile disables cloud routing, supplies an empty Groq key to both services and skips all cloud-consent actions in the browser. Python’s audit hook rejects external DNS and non-loopback socket connections in the API, worker and parser children. The Edge launch rules disable background networking and external host resolution. The guard log records process IDs and denial counts without request contents. The host’s pre-existing Ollama daemon and native libraries are outside the Python hook. A separate machine-wide disconnection run requires the external network interfaces to remain disconnected for the entire journey.

The independent verifier joins each generated answer to the exact persisted model run, checks citation spans and both approvals, requires the five expected local model IDs, and checks the network guard log. The benchmark commands, measured results and remaining limits are in the [performance report](PERFORMANCE_REPORT.md).
