# Foreground supervisor. Starts hidden children and stops only those children.
param([switch]$Development, [switch]$Presentation)
$ErrorActionPreference = 'Stop'
$repoPath = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoPath '.venv-v3\Scripts\python.exe'
$vitePath = Join-Path $repoPath 'frontend\node_modules\vite\bin\vite.js'
$nodePath = (Get-Command node.exe -ErrorAction Stop).Source
if (!(Test-Path -LiteralPath $pythonPath) -or !(Test-Path -LiteralPath $vitePath)) {
    throw 'Install dependencies first. See docs/PHASE_01_FOUNDATION.md.'
}
if ($Development) { $env:PG_DEV_MODE = 'true' }
if ($Presentation) {
    $listeners = @(Get-NetTCPConnection -LocalPort 5173,8765 -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) {
        foreach ($port in @(5173,8765)) {
            $listener = @($listeners | Where-Object { $_.LocalPort -eq $port })
            if ($listener.Count -ne 1 -or $listener[0].LocalAddress -ne '127.0.0.1') {
                throw 'The presentation requires both services on the local loopback address.'
            }
            $owner = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $listener[0].OwningProcess)
            $pattern = if ($port -eq 5173) { [regex]::Escape($vitePath) } else { [regex]::Escape($pythonPath) + '.*backend\.app\.main:create_app' }
            if (!$owner.CommandLine -or $owner.CommandLine -notmatch $pattern) {
                throw "Port $port belongs to another service. Use the sign-in page of the intended workspace."
            }
        }
        Write-Host 'Opening the presentation in the running local PolicyGuard workspace.'
        & $nodePath (Join-Path $repoPath 'scripts\open_presentation.cjs')
        if ($LASTEXITCODE -ne 0) { throw 'The presentation sign-in page did not open.' }
        return
    }
}
foreach ($port in @(8765, 5173)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is in use. Stop its service yourself or use the separate startup commands."
    }
}
$logPath = Join-Path $repoPath "logs\v3-launcher-$PID"
New-Item -ItemType Directory -Path $logPath -Force | Out-Null
$children = @()
try {
    $children += Start-Process -FilePath $pythonPath -ArgumentList '-m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8765' -WorkingDirectory $repoPath -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logPath\api.out.log" -RedirectStandardError "$logPath\api.err.log"
    $children += Start-Process -FilePath $pythonPath -ArgumentList '-m backend.app.worker' -WorkingDirectory $repoPath -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logPath\worker.out.log" -RedirectStandardError "$logPath\worker.err.log"
    $children += Start-Process -FilePath $nodePath -ArgumentList "`"$vitePath`" --host 127.0.0.1 --port 5173 --strictPort" -WorkingDirectory (Join-Path $repoPath 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput "$logPath\frontend.out.log" -RedirectStandardError "$logPath\frontend.err.log"
    $ready = $false
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        foreach ($child in $children) { if ($child.HasExited) { throw "Child process exited. Inspect $logPath" } }
        try {
            $api = Invoke-RestMethod 'http://127.0.0.1:8765/api/health/ready' -TimeoutSec 3
            $page = Invoke-WebRequest 'http://127.0.0.1:5173' -UseBasicParsing -TimeoutSec 2
            if ($api.database -eq 'ready' -and $api.worker -eq 'online' -and $page.StatusCode -eq 200) { $ready = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    if (!$ready) { throw "Startup did not become ready. Inspect $logPath; run explicit migrations first." }
    Write-Host "PolicyGuard is running at http://127.0.0.1:5173 . Logs: $logPath"
    if ($Presentation) {
        & $nodePath (Join-Path $repoPath 'scripts\open_presentation.cjs')
        if ($LASTEXITCODE -ne 0) { throw 'The presentation sign-in page did not open.' }
    } else {
        Write-Host 'Provider degradation is expected until model verification. Press Enter to stop these three processes.'
        Read-Host | Out-Null
    }
} finally {
    foreach ($child in $children) {
        if (!$child.HasExited) { Stop-Process -InputObject $child -ErrorAction SilentlyContinue; $child.WaitForExit(5000) | Out-Null }
        $child.Dispose()
    }
}
