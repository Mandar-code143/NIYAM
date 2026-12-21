<#
.SYNOPSIS
    Non-destructive one-command Windows installer for NIYAM.
.DESCRIPTION
    Validates prerequisites, installs or verifies Python and Node.js dependencies,
    preserves existing .env and SQLite records, verifies the four official PDFs,
    runs versioned DB migrations, synchronizes FTS5 and ChromaDB, and prints startup commands.
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$UseVenv,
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
    "package.json",
    ".env.example",
    "backend\app\main.py",
    "scripts\bootstrap_install.py"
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

$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
$NpmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $NodeCmd -or -not $NpmCmd) {
    throw "Node.js 18+ and npm are required on PATH. Install Node.js LTS and re-run."
}
$NodeVerRaw = (& node -v).Trim()
Write-Host "[OK] Node.js $NodeVerRaw / npm $((& npm -v).Trim())"

# Stage B: Python environment resolution (preserve existing env when compatible; create .venv only when needed)
function Test-PythonPackages([string]$PyExe) {
    & $PyExe -c "import fastapi, uvicorn, sqlalchemy, pydantic, fitz, google.genai, sentence_transformers, chromadb, numpy" 2>$null
    return ($LASTEXITCODE -eq 0)
}

$TargetPython = $null
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if ($env:VIRTUAL_ENV -and (Test-Path (Join-Path $env:VIRTUAL_ENV "Scripts\python.exe"))) {
    $TargetPython = Join-Path $env:VIRTUAL_ENV "Scripts\python.exe"
    Write-Host "[OK] Using active virtual environment: $env:VIRTUAL_ENV"
} elseif (Test-Path $VenvPython) {
    $TargetPython = $VenvPython
    Write-Host "[OK] Reusing existing .venv Python interpreter"
} elseif (-not $UseVenv -and (Test-PythonPackages "python")) {
    $TargetPython = "python"
    Write-Host "[OK] Existing global Python already satisfies NIYAM backend dependencies"
} else {
    if ($CheckOnly) {
        Write-Host "[INFO] Would create .venv and install backend\requirements.txt"
        $TargetPython = "python"
    } else {
        if (-not (Test-Path $VenvPython)) {
            Write-Host "[SETUP] Creating .venv at $ProjectRoot\.venv..."
            & python -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw "Failed to create Python virtual environment." }
        }
        $TargetPython = $VenvPython
        $ForceInstallPython = $true
    }
}

if (-not $CheckOnly) {
    $hasDeps = Test-PythonPackages $TargetPython
    if (-not $hasDeps -or $ForceInstallPython) {
        Write-Host "[SETUP] Installing Python dependencies from backend\requirements.txt..."
        & $TargetPython -m pip install --upgrade pip
        & $TargetPython -m pip install -r backend\requirements.txt
        if ($LASTEXITCODE -ne 0) { throw "pip install -r backend\requirements.txt failed." }
        if (-not (Test-PythonPackages $TargetPython)) {
            throw "Python package verification failed after pip install."
        }
    } else {
        Write-Host "[OK] Python backend dependencies verified"
    }
}

# Stage C: Frontend packages (use npm ci when lockfile exists and node_modules missing or out of sync)
if (-not $CheckOnly -and -not $SkipNpmCi) {
    if (-not (Test-Path "node_modules")) {
        if (Test-Path "package-lock.json") {
            Write-Host "[SETUP] Installing frontend packages via npm ci..."
            & npm ci
            if ($LASTEXITCODE -ne 0) { throw "npm ci failed." }
        } else {
            Write-Host "[SETUP] package-lock.json not found; installing via npm install..."
            & npm install
            if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
        }
    } else {
        Write-Host "[OK] Frontend node_modules already present (skipping destructive reinstall)"
    }
}

# Stages D-I: Python bootstrapper (.env preservation, PDF check, DB migration, corpus ingest, FTS5/Chroma sync)
$PyArgs = @("scripts\bootstrap_install.py")
if ($CheckOnly) { $PyArgs += "--check-only" }
if ($SkipDownload) { $PyArgs += "--skip-download" }
if ($SkipVectorIndex) { $PyArgs += "--skip-vector-index" }

& $TargetPython @PyArgs
$BootstrapExit = $LASTEXITCODE
if ($BootstrapExit -ne 0) {
    throw "NIYAM bootstrap failed with exit code $BootstrapExit. Check the errors printed above."
}

Write-Host "`n[DONE] NIYAM installation check/bootstrap completed." -ForegroundColor Green
exit 0
