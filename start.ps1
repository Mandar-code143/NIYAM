<#
.SYNOPSIS
    Starts NIYAM FastAPI backend (127.0.0.1:8000) and TanStack Start frontend (localhost:3000).
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { (Get-Command python -ErrorAction Stop).Source }
$NpmCmd = (Get-Command npm.cmd -ErrorAction SilentlyContinue)
if (-not $NpmCmd) { $NpmCmd = Get-Command npm -ErrorAction Stop }

if (-not (Test-Path "storage")) {
    New-Item -ItemType Directory -Path "storage" -Force | Out-Null
}
$PidFile = Join-Path $ProjectRoot "storage\niyam_runtime_pids.json"
$BackendOutLog = Join-Path $ProjectRoot "storage\backend.stdout.log"
$BackendErrLog = Join-Path $ProjectRoot "storage\backend.stderr.log"
$FrontendOutLog = Join-Path $ProjectRoot "storage\frontend.stdout.log"
$FrontendErrLog = Join-Path $ProjectRoot "storage\frontend.stderr.log"

Write-Host "`nStarting NIYAM Local Workstation..." -ForegroundColor Cyan

function Test-PortInUse([int]$Port) {
    try {
        $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        return ($null -ne $conn)
    } catch {
        return $false
    }
}

if (Test-Path $PidFile) {
    Write-Warning "Existing PID record found at $PidFile. Run .\stop.ps1 first if NIYAM is already running."
}
if ((Test-PortInUse $BackendPort) -or (Test-PortInUse $FrontendPort)) {
    throw "Port $BackendPort or $FrontendPort is already in use. Stop the existing process or run .\stop.ps1 before launching NIYAM."
}

$BackendProc = Start-Process -FilePath $PythonExe `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "$BackendPort" `
    -WorkingDirectory $ProjectRoot `
    -RedirectStandardOutput $BackendOutLog `
    -RedirectStandardError $BackendErrLog `
    -PassThru

try {
    $FrontendProc = Start-Process -FilePath $NpmCmd.Source `
        -ArgumentList "run", "dev", "--", "--port", "$FrontendPort" `
        -WorkingDirectory $ProjectRoot `
        -RedirectStandardOutput $FrontendOutLog `
        -RedirectStandardError $FrontendErrLog `
        -PassThru
} catch {
    if ($BackendProc -and -not $BackendProc.HasExited) {
        & taskkill /PID $BackendProc.Id /T /F | Out-Null
    }
    throw
}

$PidPayload = @{
    started_at    = (Get-Date).ToUniversalTime().ToString("o")
    backend_pid   = $BackendProc.Id
    frontend_pid  = $FrontendProc.Id
    backend_port  = $BackendPort
    frontend_port = $FrontendPort
} | ConvertTo-Json
Set-Content -Path $PidFile -Value $PidPayload -Encoding UTF8

# Wait for backend health readiness (max 25s)
$HealthUrl = "http://127.0.0.1:$BackendPort/api/health"
$Ready = $false
for ($i = 0; $i -lt 25; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        if ($resp.status -eq "ok") {
            $Ready = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 1
    }
}

if (-not $Ready) {
    Write-Warning "Backend did not respond on $HealthUrl within 25s. Check $BackendErrLog."
} else {
    Write-Host "[OK] Backend healthy at http://127.0.0.1:$BackendPort (PID $($BackendProc.Id))" -ForegroundColor Green
}

$AppUrl = "http://localhost:$FrontendPort"
$FrontendReady = $false
for ($i = 0; $i -lt 25; $i++) {
    try {
        $feResp = Invoke-WebRequest -Uri $AppUrl -UseBasicParsing -TimeoutSec 2
        if ($feResp.StatusCode -ge 200 -and $feResp.StatusCode -lt 500) {
            $FrontendReady = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 1
    }
}
if (-not $FrontendReady) {
    Write-Warning "Frontend did not respond on $AppUrl within 25s. Check $FrontendErrLog."
} else {
    Write-Host "[OK] Frontend ready at $AppUrl (PID $($FrontendProc.Id))" -ForegroundColor Green
}
Write-Host "[INFO] Always open $AppUrl (not 127.0.0.1:$FrontendPort or LAN IP) so session cookies and CORS match."
Write-Host "[INFO] Run .\stop.ps1 to stop both services cleanly."

if ($OpenBrowser) {
    Start-Process $AppUrl
}
