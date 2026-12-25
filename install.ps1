<#
.SYNOPSIS
    Non-destructive one-command Windows installer for NIYAM.
.DESCRIPTION
    Validates prerequisites, sets up a dedicated Python .venv (unless an active venv or -UseGlobalPython is selected),
    installs pinned backend and frontend dependencies, preserves existing .env and SQLite records,
    verifies the registered official legal-source PDFs, runs versioned DB migrations, synchronizes FTS5 and ChromaDB,
    and prints verified startup instructions.
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$UseGlobalPython,
    [switch]$ForceInstallPython,
    [switch]$SkipNpmCi,
    [switch]$SkipDownload,
    [switch]$SkipVectorIndex
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "`nNIYAM — Automated Windows Setup (Non-Destructive)" -ForegroundColor Cyan
Write-Host ("=" * 68)

# Stage A: Prerequisite validation
if ($PSVersionTable.PSVersion.Major -lt 5) {
    throw "PowerShell 5.1 or newer is required."
}
if ($env:OS -ne "Windows_NT") {
    Write-Warning "Detected non-Windows environment; continuing carefully."
}

$RequiredFiles = @(
    "backend\requirements.txt",
    "backend\constraints.tested-py310.txt",
    "package.json",
    "package-lock.json",
    ".env.example",
    "backend\app\main.py",
    "scripts\bootstrap_install.py",
    "scripts\bootstrap_evaluation_data.py",
    "scripts\download_sources.py",
    "scripts\verify_sources.py"
)
foreach ($rel in $RequiredFiles) {
    if (-not (Test-Path (Join-Path $ProjectRoot $rel))) {
        throw "Required project file missing: $rel. Run install.ps1 from the repository root."
    }
}

$qualifier = Split-Path -Qualifier $ProjectRoot
if ($qualifier) {
    $driveInfo = [System.IO.DriveInfo]::new($qualifier)
    if ($driveInfo.AvailableFreeSpace -lt 2GB) {
        $freeGb = [math]::Round($driveInfo.AvailableFreeSpace / 1GB, 2)
        Write-Warning "Low disk space on drive ${qualifier}: $freeGb GB free (2 GB+ recommended for dependencies and embeddings)."
    }
}

$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    throw "Python 3.10+ was not found on PATH. Install Python 3.10 or 3.11 from python.org and re-run."
}
$PyVerRaw = (& python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')").Trim()
$PyParts = $PyVerRaw.Split(".")
if ([int]$PyParts[0] -lt 3 -or ([int]$PyParts[0] -eq 3 -and [int]$PyParts[1] -lt 10)) {
    throw "Python $PyVerRaw detected; NIYAM requires Python 3.10 or newer."
}
Write-Host "[OK] Python $PyVerRaw"
if (-not ($PyParts[0] -eq "3" -and $PyParts[1] -eq "10")) {
    Write-Warning "Verified lockfile backend\constraints.tested-py310.txt targets Python 3.10.11; Python $PyVerRaw will install bounded ranges from backend\requirements.txt."
}

$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
$NpmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $NodeCmd -or -not $NpmCmd) {
    throw "Node.js ^20.19.0 or >=22.12.0 (required by Vite 8.1.7) and npm are required on PATH. Install a supported Node.js LTS release and re-run."
}
$NodeVerRaw = (& node -v).Trim()
if ($NodeVerRaw -notmatch '^v(\d+)\.(\d+)\.(\d+)') {
    throw "Unable to parse Node.js version string '$NodeVerRaw'. Required: ^20.19.0 || >=22.12.0."
}
$NodeMajor = [int]$Matches[1]
$NodeMinor = [int]$Matches[2]
$NodeSupported = (($NodeMajor -eq 20 -and $NodeMinor -ge 19) -or ($NodeMajor -eq 22 -and $NodeMinor -ge 12) -or ($NodeMajor -gt 22))
if (-not $NodeSupported) {
    throw "Unsupported Node.js version $NodeVerRaw detected. Vite 8.1.7 requires Node.js ^20.19.0 or >=22.12.0 (Node 18, 19, 20.18, 21, and 22.11 are unsupported)."
}
Write-Host "[OK] Node.js $NodeVerRaw / npm $((& npm -v).Trim())"

# Stage B: Python environment resolution (default clean-machine path creates/uses .venv)
function Test-PythonPackages([string]$PyExe) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $PyExe -c "import importlib.util, sys; mods=['fastapi','uvicorn','sqlalchemy','pydantic','fitz','google.genai','openai','multipart','argon2','bs4','lxml','sentence_transformers','chromadb','numpy']; sys.exit(0 if all(importlib.util.find_spec(m) is not None for m in mods) else 1)" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Invoke-NativeChecked([scriptblock]$Cmd, [string]$FailMessage) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Cmd
        if ($LASTEXITCODE -ne 0) {
            throw $FailMessage
        }
    } finally {
        $ErrorActionPreference = $prev
    }
}

$TargetPython = $null
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if ($env:VIRTUAL_ENV -and (Test-Path (Join-Path $env:VIRTUAL_ENV "Scripts\python.exe"))) {
    $TargetPython = Join-Path $env:VIRTUAL_ENV "Scripts\python.exe"
    Write-Host "[OK] Using active virtual environment: $env:VIRTUAL_ENV"
} elseif (Test-Path $VenvPython) {
    $TargetPython = $VenvPython
    Write-Host "[OK] Reusing existing .venv Python interpreter"
} elseif ($UseGlobalPython -and (Test-PythonPackages "python")) {
    $TargetPython = "python"
    Write-Host "[OK] Using compatible global Python (-UseGlobalPython)"
} else {
    if ($CheckOnly) {
        if (Test-PythonPackages "python") {
            Write-Host "[OK] CheckOnly: global Python satisfies NIYAM dependencies (.venv would be created during full install)"
            $TargetPython = "python"
        } else {
            throw "CheckOnly failed: neither .venv nor global Python has all NIYAM packages installed. Run install.ps1 without -CheckOnly."
        }
    } else {
        Write-Host "[SETUP] Creating dedicated Python virtual environment at $ProjectRoot\.venv..."
        Invoke-NativeChecked { & python -m venv .venv } "Failed to create Python virtual environment at .venv."
        if (-not (Test-Path $VenvPython)) {
            throw "Failed to create Python virtual environment at .venv."
        }
        $TargetPython = $VenvPython
        $ForceInstallPython = $true
    }
}

if (-not $CheckOnly) {
    $hasDeps = Test-PythonPackages $TargetPython
    if (-not $hasDeps -or $ForceInstallPython) {
        Write-Host "[SETUP] Installing Python dependencies from backend\requirements.txt..."
        Invoke-NativeChecked { & $TargetPython -m pip install --upgrade pip } "pip upgrade failed."
        if ($PyParts[0] -eq "3" -and $PyParts[1] -eq "10" -and (Test-Path "backend\constraints.tested-py310.txt")) {
            Write-Host "[SETUP] Applying verified Python 3.10 constraints (backend\constraints.tested-py310.txt)..."
            Invoke-NativeChecked { & $TargetPython -m pip install -r backend\requirements.txt -c backend\constraints.tested-py310.txt } "pip install with constraints failed."
        } else {
            Invoke-NativeChecked { & $TargetPython -m pip install -r backend\requirements.txt } "pip install -r backend\requirements.txt failed."
        }
        if (-not (Test-PythonPackages $TargetPython)) {
            throw "Python package verification failed after pip install."
        }
    } else {
        Write-Host "[OK] Python backend dependencies verified"
    }
}

# Stage C: Frontend packages (use npm ci when lockfile exists and node_modules missing)
if (-not $CheckOnly -and -not $SkipNpmCi) {
    if (-not (Test-Path "node_modules")) {
        if (Test-Path "package-lock.json") {
            Write-Host "[SETUP] Installing frontend packages via npm ci..."
            Invoke-NativeChecked { & npm ci } "npm ci failed."
        } else {
            Write-Host "[SETUP] package-lock.json not found; installing via npm install..."
            Invoke-NativeChecked { & npm install } "npm install failed."
        }
    } else {
        Write-Host "[OK] Frontend node_modules already present (skipping destructive reinstall)"
    }
}

# Stages D-I: Python bootstrapper (.env preservation, PDF check, DB migration, corpus ingest, FTS5/Chroma sync, eval dataset)
$PyArgs = @("scripts\bootstrap_install.py")
if ($CheckOnly) { $PyArgs += "--check-only" }
if ($SkipDownload) { $PyArgs += "--skip-download" }
if ($SkipVectorIndex) { $PyArgs += "--skip-vector-index" }

$prevErr = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $TargetPython @PyArgs
$BootstrapExit = $LASTEXITCODE
$ErrorActionPreference = $prevErr
if ($BootstrapExit -ne 0) {
    Write-Error "NIYAM bootstrap failed or is incomplete (exit code $BootstrapExit). Check errors/warnings above."
    exit $BootstrapExit
}

Write-Host "`nRecommended Launch Commands:" -ForegroundColor Cyan
Write-Host "  One-command launch : .\start.ps1"
Write-Host "  Manual Backend     : $TargetPython -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000"
Write-Host "  Manual Frontend    : `$env:NITRO_PRESET='node-server'; npm run build; `$env:PORT='3000'; `$env:HOST='localhost'; node .output\server\index.mjs"
Write-Host "  Browser URL        : http://localhost:3000"
Write-Host "`n[DONE] NIYAM installation check/bootstrap completed." -ForegroundColor Green
exit 0
