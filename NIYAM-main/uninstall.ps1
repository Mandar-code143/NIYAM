<#
.SYNOPSIS
    Safe, reversible NIYAM workspace uninstaller.
.DESCRIPTION
    Stops NIYAM processes and removes generated environments/build artifacts (.venv, node_modules, .output).
    NEVER deletes .env, storage\niyam.db, ChromaDB user data, data\uploads, or reports unless -RemoveUserData is explicitly passed.
#>
[CmdletBinding()]
param(
    [switch]$RemoveUserData,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "`nNIYAM — Safe Uninstall" -ForegroundColor Yellow
Write-Host ("=" * 56)

$StopScript = Join-Path $ProjectRoot "stop.ps1"
if (Test-Path $StopScript) {
    & $StopScript
}

$RuntimeTargets = @(".venv", "node_modules", ".output", ".nitro")
foreach ($rel in $RuntimeTargets) {
    $full = Join-Path $ProjectRoot $rel
    if (Test-Path $full) {
        if (-not $Yes) {
            $confirm = Read-Host "Remove generated runtime directory '$rel'? [y/N]"
            if ($confirm -notin @("y", "Y", "yes", "YES")) {
                Write-Host "[SKIP] Preserved $rel"
                continue
            }
        }
        Remove-Item -Path $full -Recurse -Force
        Write-Host "[OK] Removed $rel"
    }
}

if ($RemoveUserData) {
    if (-not $Yes) {
        $confirmData = Read-Host "WARNING: -RemoveUserData deletes .env, storage\, data\uploads\, and reports\. Type DELETE to confirm"
        if ($confirmData -ne "DELETE") {
            Write-Host "[ABORT] Preserved all user data, .env, SQLite DB, and reports."
            exit 0
        }
    }
    foreach ($dataRel in @(".env", "storage", "data\uploads", "reports")) {
        $full = Join-Path $ProjectRoot $dataRel
        if (Test-Path $full) {
            Remove-Item -Path $full -Recurse -Force
            Write-Host "[REMOVED] $dataRel"
        }
    }
} else {
    Write-Host "[PRESERVED] .env, storage\, data\uploads\, and reports\ were kept intact (pass -RemoveUserData to purge)." -ForegroundColor Green
}

Write-Host "[DONE] Uninstall finished." -ForegroundColor Green
