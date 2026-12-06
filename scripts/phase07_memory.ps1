param([Parameter(Mandatory)][string]$OutputFile, [Parameter(Mandatory)][int]$WorkerId,
      [Parameter(Mandatory)][int]$ClientId)
$ErrorActionPreference = 'Stop'
'unix_ms,client_bytes,worker_bytes,ollama_bytes' | Set-Content -LiteralPath $OutputFile
$workerIds = @($WorkerId) + @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $WorkerId AND Name = 'python.exe'" | Select-Object -ExpandProperty ProcessId)
while ($null -ne (Get-Process -Id $ClientId -ErrorAction SilentlyContinue)) {
    $processes = @(Get-Process -Name 'ollama*','llama-server','python' -ErrorAction SilentlyContinue)
    $clientBytes = ($processes | Where-Object Id -eq $ClientId).WorkingSet64
    $workerBytes = ($processes | Where-Object { $_.Id -in $workerIds } | Measure-Object WorkingSet64 -Sum).Sum
    $ollamaBytes = ($processes | Where-Object ProcessName -ne 'python' | Measure-Object WorkingSet64 -Sum).Sum
    "$([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()),$([long]$clientBytes),$([long]$workerBytes),$([long]$ollamaBytes)" | Add-Content -LiteralPath $OutputFile
    Start-Sleep -Seconds 1
}
