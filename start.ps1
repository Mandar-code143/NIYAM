<#
.SYNOPSIS
    Starts NIYAM FastAPI backend (127.0.0.1:8000) and TanStack Start frontend (localhost:3000).
    Verifies both services become ready; cleans up only its own child processes and exits nonzero on failure.
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000,
    [switch]$RebuildFrontend,
    [switch]$DevMode,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

if (-not (Test-Path (Join-Path $ProjectRoot "backend\app\main.py")) -or -not (Test-Path (Join-Path $ProjectRoot "package.json"))) {
    throw "Run start.ps1 from the NIYAM repository root."
}

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { (Get-Command python -ErrorAction Stop).Source }
$NpmCmd = (Get-Command npm.cmd -ErrorAction SilentlyContinue)
if (-not $NpmCmd) { $NpmCmd = Get-Command npm -ErrorAction Stop }
if (-not (Test-Path (Join-Path $ProjectRoot "node_modules"))) {
    throw "node_modules is missing. Run install.ps1 before starting NIYAM."
}

if (-not (Test-Path "storage")) {
    New-Item -ItemType Directory -Path "storage" -Force | Out-Null
}
$PidFile = Join-Path $ProjectRoot "storage\niyam_runtime_pids.json"
$BackendOutLog = Join-Path $ProjectRoot "storage\backend.stdout.log"
$BackendErrLog = Join-Path $ProjectRoot "storage\backend.stderr.log"
$FrontendOutLog = Join-Path $ProjectRoot "storage\frontend.stdout.log"
$FrontendErrLog = Join-Path $ProjectRoot "storage\frontend.stderr.log"

function Test-PortInUse([int]$Port) {
    try {
        $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        return ($null -ne $conn)
    } catch {
        return $false
    }
}

function Stop-OwnedProcess($Proc) {
    if ($null -ne $Proc) {
        try {
            if (-not $Proc.HasExited) {
                & taskkill /PID $Proc.Id /T /F 2>$null | Out-Null
            }
        } catch {
            # Ignore already-exited race
        }
    }
}

Write-Host "`nStarting NIYAM Local Workstation..." -ForegroundColor Cyan

if (Test-Path $PidFile) {
    Write-Warning "Existing PID record found at $PidFile. Run .\stop.ps1 first if NIYAM is already running."
}
if ((Test-PortInUse $BackendPort) -or (Test-PortInUse $FrontendPort)) {
    throw "Port $BackendPort or $FrontendPort is already in use. Stop the existing process or run .\stop.ps1 before launching NIYAM."
}

$BackendProc = $null
$FrontendProc = $null
$NodeCmd = Get-Command node -ErrorAction Stop
$ServerEntry = Join-Path $ProjectRoot ".output\server\index.mjs"
$NitroMeta = Join-Path $ProjectRoot ".output\nitro.json"

function Test-NodeServerBuildReady {
    if (-not (Test-Path $ServerEntry) -or -not (Test-Path $NitroMeta)) {
        return $false
    }
    try {
        $meta = Get-Content -Path $NitroMeta -Raw | ConvertFrom-Json
        return ($meta.preset -eq "node-server")
    } catch {
        return $false
    }
}

try {
    if (-not $DevMode) {
        if ($RebuildFrontend -or -not (Test-NodeServerBuildReady)) {
            Write-Host "[INFO] Building standalone Node.js frontend server (NITRO_PRESET=node-server)..." -ForegroundColor Cyan
            $prevPreset = $env:NITRO_PRESET
            try {
                $env:NITRO_PRESET = "node-server"
                & $NpmCmd.Source run build
                if ($LASTEXITCODE -ne 0) {
                    throw "Frontend production build failed (exit code $LASTEXITCODE)."
                }
            } finally {
                if ($null -eq $prevPreset) {
                    Remove-Item Env:NITRO_PRESET -ErrorAction SilentlyContinue
                } else {
                    $env:NITRO_PRESET = $prevPreset
                }
            }
        }
    }

    $BackendProc = Start-Process -FilePath $PythonExe `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $ProjectRoot `
        -RedirectStandardOutput $BackendOutLog `
        -RedirectStandardError $BackendErrLog `
        -PassThru

    if ($DevMode) {
        $FrontendProc = Start-Process -FilePath $NpmCmd.Source `
            -ArgumentList "run", "dev", "--", "--port", "$FrontendPort" `
            -WorkingDirectory $ProjectRoot `
            -RedirectStandardOutput $FrontendOutLog `
            -RedirectStandardError $FrontendErrLog `
            -PassThru
    } else {
        $prevPort = $env:PORT
        $prevNitroPort = $env:NITRO_PORT
        $prevHost = $env:HOST
        try {
            $env:PORT = "$FrontendPort"
            $env:NITRO_PORT = "$FrontendPort"
            $env:HOST = "localhost"
            $FrontendProc = Start-Process -FilePath $NodeCmd.Source `
                -ArgumentList ".output\server\index.mjs" `
                -WorkingDirectory $ProjectRoot `
                -RedirectStandardOutput $FrontendOutLog `
                -RedirectStandardError $FrontendErrLog `
                -PassThru
        } finally {
            if ($null -eq $prevPort) { Remove-Item Env:PORT -ErrorAction SilentlyContinue } else { $env:PORT = $prevPort }
            if ($null -eq $prevNitroPort) { Remove-Item Env:NITRO_PORT -ErrorAction SilentlyContinue } else { $env:NITRO_PORT = $prevNitroPort }
            if ($null -eq $prevHost) { Remove-Item Env:HOST -ErrorAction SilentlyContinue } else { $env:HOST = $prevHost }
        }
    }

    $PidPayload = @{
        started_at    = (Get-Date).ToUniversalTime().ToString("o")
        backend_pid   = $BackendProc.Id
        frontend_pid  = $FrontendProc.Id
        backend_port  = $BackendPort
        frontend_port = $FrontendPort
    } | ConvertTo-Json
    Set-Content -Path $PidFile -Value $PidPayload -Encoding UTF8

    # Wait for backend health readiness (max 30s)
    $HealthUrl = "http://127.0.0.1:$BackendPort/api/health"
    $BackendReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($BackendProc.HasExited) {
            throw "Backend exited prematurely (exit code $($BackendProc.ExitCode)). Check $BackendErrLog."
        }
        try {
            $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 3
            if ($resp.status -eq "ok") {
                $BackendReady = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $BackendReady) {
        throw "Backend did not respond healthy on $HealthUrl within 30s. Check $BackendErrLog."
    }

    # Wait for frontend readiness (max 60s, 10s per request for cold SSR)
    $AppUrl = "http://localhost:$FrontendPort"
    $FrontendReady = $false
    $Deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $Deadline) {
        if ($FrontendProc.HasExited) {
            throw "Frontend exited prematurely (exit code $($FrontendProc.ExitCode)). Check $FrontendErrLog."
        }
        try {
            $feResp = Invoke-WebRequest -Uri $AppUrl -UseBasicParsing -TimeoutSec 10
            if ($feResp.StatusCode -ge 200 -and $feResp.StatusCode -lt 400) {
                $FrontendReady = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $FrontendReady) {
        throw "Frontend did not respond HTTP 2xx/3xx on $AppUrl within 60s. Check $FrontendErrLog."
    }
} catch {
    Write-Error $_
    Stop-OwnedProcess $FrontendProc
    Stop-OwnedProcess $BackendProc
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host "[INFO] Logs: $BackendErrLog | $FrontendErrLog" -ForegroundColor Yellow
    exit 1
}

Write-Host "[OK] Backend healthy at http://127.0.0.1:$BackendPort (PID $($BackendProc.Id))" -ForegroundColor Green
Write-Host "[OK] Frontend ready at $AppUrl (PID $($FrontendProc.Id))" -ForegroundColor Green
Write-Host "[INFO] Always open $AppUrl (not 127.0.0.1:$FrontendPort or LAN IP) so session cookies and CORS match."
Write-Host "[INFO] Logs: $BackendErrLog | $FrontendErrLog"
Write-Host "[INFO] Run .\stop.ps1 to stop both services cleanly."

if ($OpenBrowser) {
    Start-Process $AppUrl
}
exit 0
