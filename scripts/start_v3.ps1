param(
    [Parameter(Mandatory=$true)][ValidateSet('api','worker','frontend')][string]$Service,
    [switch]$Development
)
$ErrorActionPreference = 'Stop'
$repoPath = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoPath '.venv-v3\Scripts\python.exe'
if ($Development) { $env:PG_DEV_MODE = 'true' }
Push-Location $repoPath
try {
    switch ($Service) {
        'api' { & $pythonPath -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8765 }
        'worker' { & $pythonPath -m backend.app.worker }
        'frontend' {
            Push-Location (Join-Path $repoPath 'frontend')
            try { & npm.cmd run dev } finally { Pop-Location }
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "$Service exited with code $LASTEXITCODE" }
} finally { Pop-Location }
