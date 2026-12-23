# NIYAM — Day 5 Clean-Checkout Installation Report

**Verification Timestamp:** 2026-12-22T14:28:03Z (clean archive extraction & full install) + 2026-12-22T14:32:10Z (API smoke check)  
**Target Environment:** Windows 11/NT (`PowerShell 5.1`, `Python 3.10.11`, `Node.js v24.17.0`, `npm 11.12.1`)

---

## 1. Test Scope & Honest Environment Boundary

- **What was tested:** Extracted the release archive into an isolated directory outside the project workspace (`C:\Users\manda\AppData\Local\Temp\niyam-clean-verify\niyam-v1.0.0`) containing **no** `.venv`, **no** `node_modules`, **no** `.env`, **no** SQLite DB, and **no** ChromaDB directory, then ran `powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1` following the README instructions.
- **Honest Machine Limitation:** This verification ran in an isolated temporary directory on the development Windows workstation rather than on a separate physical computer or VM. Global npm/pip caches existed on the host OS, while the workspace itself (`.venv`, `node_modules`, `.env`, `storage/niyam.db`, `storage/chroma`) started completely empty.

---

## 2. Observed Execution & Timing

- **Total Elapsed Install Time (`install.ps1`):** **8m 32s** (under the 15-minute target).
- **Stages Observed:**
  1. Prerequisite check (`Python 3.10`, `Node.js v24.17.0 / npm 11.12.1`): `[OK]`.
  2. Virtual environment creation (`.venv`) and `pip install -r backend\requirements.txt`: installed pinned packages (`fastapi-0.162.5`, `uvicorn-0.54.0`, `pydantic-2.14.4`, `sqlalchemy-2.0.59`, `pymupdf-1.28.2`, `google_genai-1.75.0`, `openai-2.54.0`, `argon2-cffi-25.1.0`, `beautifulsoup4-4.15.0`, `lxml-6.2.1`, `sentence-transformers-5.7.0`, `chromadb-1.5.9`, `numpy-2.2.6`, `torch-2.14.1`).
  3. Frontend `npm ci`: installed `518` packages cleanly from `package-lock.json`.
  4. Environment bootstrap: `.env` created from `.env.example` (`gemini_configured=False`, no API keys leaked or overwritten).
  5. Official PDF validation: `4/4 valid`.
  6. Database migrations (`scripts/upgrade_db.py --check`): applied revisions `0001`..`0008` (`current_revision: "0008_evaluation_provider_metadata"`, `table_count: 32`, `up_to_date: true`).
  7. Corpus & Index bootstrap: `4 docs, 209 provisions, 237 chunks`, `FTS5 Synchronized: True`, `Vector Index Status: completed (237 indexed chunks)`.
- **Isolated API Smoke Verification:**
  - `GET /api/health` -> `200` (`status: ok`, `database_connected: True`, `app_version: 1.0.0`, `4/209/237`)
  - `POST /api/auth/setup` -> `201`
  - `GET /api/library/search?q=43A` -> `200` (`4` matching provisions)
  - `POST /api/matters` -> `201`
  - `POST /api/threads` -> `201`
  - `POST /api/research/ask` -> `200` (`llm_not_configured` honest status without `.env` API key)
- **Cleanup:** Removed temporary directory `C:\Users\manda\AppData\Local\Temp\niyam-clean-verify` after verification.
