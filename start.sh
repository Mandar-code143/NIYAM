#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"
VENV_PY="$PROJECT_ROOT/.venv/bin/python"
SERVER_ENTRY="$PROJECT_ROOT/.output/server/index.mjs"

if [[ ! -x "$VENV_PY" ]]; then
  echo "Error: .venv not found. Run ./install.sh first." >&2
  exit 1
fi

if [[ ! -f "$SERVER_ENTRY" ]]; then
  echo "[INFO] Building standalone Node.js frontend server (NITRO_PRESET=node-server)..."
  NITRO_PRESET=node-server npm run build
fi

BACKEND_PID=""
FRONTEND_PID=""
cleanup() {
  if [[ -n "$FRONTEND_PID" ]] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

"$VENV_PY" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port "$BACKEND_PORT" &
BACKEND_PID=$!

PORT="$FRONTEND_PORT" NITRO_PORT="$FRONTEND_PORT" HOST="localhost" node "$SERVER_ENTRY" &
FRONTEND_PID=$!

echo "[OK] Backend PID=$BACKEND_PID (http://127.0.0.1:$BACKEND_PORT)"
echo "[OK] Frontend PID=$FRONTEND_PID (http://localhost:$FRONTEND_PORT)"
echo "[INFO] Open http://localhost:$FRONTEND_PORT in your browser. Press Ctrl+C to stop both services."

wait -n "$BACKEND_PID" "$FRONTEND_PID"
