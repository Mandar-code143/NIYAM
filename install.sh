#!/usr/bin/env bash
set -euo pipefail

# Non-destructive CPU-only Linux / macOS installer for NIYAM (< 2 GB total footprint)
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

ALLOW_DEGRADED=0
CHECK_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --allow-degraded) ALLOW_DEGRADED=1 ;;
    --check-only) CHECK_ONLY=1 ;;
    *)
      echo "Unknown option: $arg (supported: --check-only, --allow-degraded)" >&2
      exit 2
      ;;
  esac
done

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Error: Python 3.10+ not found on PATH." >&2
  exit 1
fi

"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3, 10), f"Python {sys.version} < 3.10"'
echo "[OK] $($PYTHON_BIN --version)"

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Error: Node.js ^20.19.0 or >=22.12.0 and npm are required on PATH." >&2
  exit 1
fi
node -e 'const [maj,min]=process.versions.node.split(".").map(Number); if(!((maj===20&&min>=19)||(maj===22&&min>=12)||maj>22)){console.error("Unsupported Node.js "+process.version); process.exit(1);}'
echo "[OK] Node.js $(node -v) / npm $(npm -v)"

if [[ ! -x ".venv/bin/python" ]]; then
  if [[ "$CHECK_ONLY" -eq 1 ]]; then
    echo "CheckOnly failed: .venv not found. Run ./install.sh first." >&2
    exit 1
  fi
  echo "[SETUP] Creating .venv..."
  "$PYTHON_BIN" -m venv .venv
fi

VENV_PY="$PROJECT_ROOT/.venv/bin/python"

if [[ "$CHECK_ONLY" -eq 0 ]]; then
  echo "[SETUP] Installing CPU-only PyTorch (avoids multi-GB CUDA wheels on Linux)..."
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  echo "[SETUP] Installing backend dependencies from backend/requirements.txt..."
  "$VENV_PY" -m pip install -r backend/requirements.txt

  if [[ ! -d "node_modules" ]]; then
    echo "[SETUP] Installing frontend dependencies via npm ci..."
    npm ci
  else
    echo "[OK] node_modules already present (skipping reinstall)."
  fi
  echo "[SETUP] Building standalone Node.js frontend server (NITRO_PRESET=node-server)..."
  NITRO_PRESET=node-server npm run build
fi

BOOTSTRAP_ARGS=("scripts/bootstrap_install.py")
if [[ "$CHECK_ONLY" -eq 1 ]]; then BOOTSTRAP_ARGS+=("--check-only"); fi
if [[ "$ALLOW_DEGRADED" -eq 1 ]]; then BOOTSTRAP_ARGS+=("--allow-degraded"); fi

"$VENV_PY" "${BOOTSTRAP_ARGS[@]}"

echo ""
echo "[DONE] NIYAM Linux/macOS setup finished."
echo "  Start both services : ./start.sh"
echo "  Browser URL         : http://localhost:3000"
