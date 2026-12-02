param([string]$Workspace = (Resolve-Path "$PSScriptRoot\..\..\..\..").Path)
$ErrorActionPreference = 'Stop'
$evidence = Join-Path $PSScriptRoot '..\evidence\startup-cases.jsonl'
Set-Content -LiteralPath $evidence -Value ([string]::Empty) -NoNewline -Encoding utf8
function Write-Case($ids, $passed, $actual, $data, $defect = '', $duration = $null) {
    [ordered]@{ ids = @($ids); status = $(if ($passed) {'Pass'} else {'Fail'}); method = 'Isolated copy of documented start-dev.ps1';
        actual = $actual; data = $data; defect = $defect; duration_seconds = $duration
    } | ConvertTo-Json -Compress -Depth 5 | Add-Content -LiteralPath $evidence -Encoding utf8
    Write-Output "$ids : $actual"
}
function Get-FreePort {
    $socket = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    $socket.Start()
    try { return $socket.LocalEndpoint.Port } finally { $socket.Stop() }
}
function Wait-ForHealth($port) {
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        try {
            $h = Invoke-RestMethod "http://127.0.0.1:$port/api/health" -TimeoutSec 2
            if ($h.status -eq 'ok') { return $true }
        } catch { Start-Sleep -Milliseconds 300 }
    }
    return $false
}
$qaTemp = Join-Path ([IO.Path]::GetTempPath()) ('sourceiq-release-start-' + [guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $qaTemp)
$qaApi = Get-FreePort
$qaUi = Get-FreePort
if ($qaApi -eq $qaUi) { $qaUi = Get-FreePort }
# Test copy only: force isolated ports, track child IDs and capture logs.
$launch = Get-Content -LiteralPath (Join-Path $Workspace 'start-dev.ps1') -Raw
$launch = $launch.Replace('$root = $PSScriptRoot', ('$root = ' + "'" + $Workspace + "'"))
$launch = $launch.Replace('uvicorn app.main:app --reload"', "uvicorn app.main:app --reload --port $qaApi" + '"')
$launch = $launch.Replace('run dev"', "run dev -- --port $qaUi" + '"')
$launch = $launch.Replace('-WindowStyle Hidden -ArgumentList @(', '-WindowStyle Hidden -PassThru -ArgumentList @(')
$launch = $launch.Replace('-WorkingDirectory $backend', '-WorkingDirectory $backend -RedirectStandardOutput ("$env:SOURCEIQ_QA_LOG.api.out") -RedirectStandardError ("$env:SOURCEIQ_QA_LOG.api.err")')
$launch = $launch.Replace('-WorkingDirectory $frontend', '-WorkingDirectory $frontend -RedirectStandardOutput ("$env:SOURCEIQ_QA_LOG.ui.out") -RedirectStandardError ("$env:SOURCEIQ_QA_LOG.ui.err")')
$file = Join-Path $qaTemp 'qa-start-dev.ps1'
Set-Content -LiteralPath $file -Value $launch -Encoding utf8
$env:DATABASE_URL = "sqlite:///$qaTemp/audit.db" -replace '\\','/'
$env:PYTHONDONTWRITEBYTECODE = '1'
$roots = @()
$time = [diagnostics.stopwatch]::StartNew()
try {
    $env:SOURCEIQ_QA_LOG = Join-Path $qaTemp 'first'
    $roots += @(& $file)
    $apiHealthy = Wait-ForHealth $qaApi
    $uiHttp = 0
    for ($attempt=0; $attempt -lt 25; $attempt++) {
        try { $uiHttp = (Invoke-WebRequest -Uri "http://127.0.0.1:$qaUi/events/new" -TimeoutSec 2).StatusCode; break }
        catch { Start-Sleep -Milliseconds 250 }
    }
    Write-Case A01 ($apiHealthy -and $uiHttp -eq 200) "Documented launcher variant started API=$apiHealthy and RFx page HTTP $uiHttp" @{apiPort=$qaApi;uiPort=$qaUi;qaCopy='ports, output capture and database isolated'} '' $time.Elapsed.TotalSeconds
    $startupError = Get-Content -LiteralPath (Join-Path $qaTemp 'first.api.err') -Raw -ErrorAction SilentlyContinue
    Write-Case A10 (-not ($startupError -match 'Traceback|sk-proj-[A-Za-z0-9_]{15,}')) 'Isolated first-start stderr contained no stack trace or recognizable credential' @{startupComplete=($startupError -match 'startup complete')}
    $env:SOURCEIQ_QA_LOG = Join-Path $qaTemp 'second'
    $repeatStarted = [diagnostics.stopwatch]::StartNew()
    $roots += @(& $file)
    $conflict=$false
    $alternate=$false
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        $apiLog = Get-Content -LiteralPath (Join-Path $qaTemp 'second.api.err') -Raw -ErrorAction SilentlyContinue
        $viteLog = Get-Content -LiteralPath (Join-Path $qaTemp 'second.ui.out') -Raw -ErrorAction SilentlyContinue
        $conflict = $apiLog -match '10048|address already in use|only one usage|error while attempting to bind'
        $alternate = $viteLog -match 'Port.*is in use|trying another one'
        if ($conflict -and $alternate) { break }
        Start-Sleep -Milliseconds 250
    }
    Write-Case A02 (-not ($conflict -or $alternate)) "Second isolated launch reported backend port conflict=$conflict and Vite alternate port=$alternate" @{backendPortConflict=$conflict;viteFallback=$alternate} 'QA-P5-09' $repeatStarted.Elapsed.TotalSeconds
}
finally {
    $snapshot = @(Get-CimInstance Win32_Process)
    $owned = [Collections.Generic.HashSet[int]]::new()
    foreach ($root in $roots) { if ($root -is [System.Diagnostics.Process]) { [void]$owned.Add($root.Id) } }
    do {
        $previousCount = $owned.Count
        foreach ($p in $snapshot) { if ($owned.Contains([int]$p.ParentProcessId)) { [void]$owned.Add([int]$p.ProcessId) } }
    } while ($owned.Count -ne $previousCount)
    foreach ($processIdToStop in $owned) { Stop-Process -Id $processIdToStop -ErrorAction SilentlyContinue }
}
