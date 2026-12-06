param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('extractor','auditor','critic','repair_writer','explainer')]
    [string]$Role,
    [ValidateSet('hybrid','offline')][string]$Profile = 'hybrid'
)
$ErrorActionPreference = 'Stop'
$policyguardRoot = Split-Path $PSScriptRoot -Parent
$policyguardPython = Join-Path $policyguardRoot 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $policyguardPython)) { $policyguardPython = 'python' }
& $policyguardPython (Join-Path $PSScriptRoot 'pilot.py') --role $Role --profile $Profile
exit $LASTEXITCODE
