<#
.SYNOPSIS
    Cleanly stops NIYAM background processes recorded by start.ps1.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $ProjectRoot "storage\niyam_runtime_pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "[INFO] No active PID record found at $PidFile. Nothing to stop."
    exit 0
}

$Data = Get-Content -Path $PidFile -Raw | ConvertFrom-Json
foreach ($Prop in @("backend_pid", "frontend_pid")) {
    $PidVal = $Data.$Prop
    if ($PidVal) {
        try {
            $proc = Get-Process -Id ([int]$PidVal) -ErrorAction Stop
            & taskkill /PID $proc.Id /T /F | Out-Null
            Write-Host "[OK] Stopped $Prop (PID $PidVal)"
        } catch {
            Write-Host "[INFO] Process $Prop (PID $PidVal) is no longer running."
        }
    }
}

Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "[DONE] NIYAM processes stopped." -ForegroundColor Green
