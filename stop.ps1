<#
.SYNOPSIS
    Cleanly stops NIYAM background processes recorded by start.ps1.
    Validates PID payload and process names so unrelated user processes are never killed.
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

try {
    $Data = Get-Content -Path $PidFile -Raw | ConvertFrom-Json
    if ($null -eq $Data) { throw "PID file is empty." }
} catch {
    Write-Warning "Malformed PID record at $PidFile ($($_.Exception.Message)). Removing stale PID file."
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
    exit 1
}

$AllowedNames = @{
    backend_pid  = @("python", "python3", "uvicorn")
    frontend_pid = @("cmd", "node", "npm")
}

foreach ($Prop in @("backend_pid", "frontend_pid")) {
    $PidVal = $Data.$Prop
    if ($null -eq $PidVal) { continue }
    try {
        $pidInt = [int]$PidVal
        $proc = Get-Process -Id $pidInt -ErrorAction Stop
        $procName = $proc.ProcessName.ToLowerInvariant()
        if ($AllowedNames[$Prop] -notcontains $procName) {
            Write-Warning "Skipping $Prop PID $pidInt because process name '$procName' does not match expected NIYAM runtime."
            continue
        }
        & taskkill /PID $pidInt /T /F 2>$null | Out-Null
        Write-Host "[OK] Stopped $Prop (PID $pidInt, $procName)"
    } catch {
        Write-Host "[INFO] Process $Prop (PID $PidVal) is no longer running."
    }
}

Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "[DONE] NIYAM processes stopped." -ForegroundColor Green
exit 0
