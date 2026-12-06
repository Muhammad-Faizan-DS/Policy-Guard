param([string]$OutputPath = '')
$ErrorActionPreference = 'Stop'
$policyguardRoot = Split-Path $PSScriptRoot -Parent
$policyguardPython = Join-Path $policyguardRoot 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $policyguardPython)) { $policyguardPython = 'python' }
if (-not $OutputPath) { $OutputPath = Join-Path $policyguardRoot 'logs\v3-phase00\doctor.json' }
& $policyguardPython (Join-Path $PSScriptRoot 'doctor.py') --output $OutputPath
exit $LASTEXITCODE
