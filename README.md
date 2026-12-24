# NIYAM — Cited Legal Research Assistant for Indian IT & Data Protection Law (`v1.0.0`)

**NIYAM** is a local-first, role-isolated AI statutory legal research workstation designed for Indian Information Technology and Data Protection law. Every research response retrieves exact statutory provisions through hybrid search (exact statutory identifier lookup + SQLite FTS5 + ChromaDB semantic search fused via Reciprocal Rank Fusion), generates structured answers with a configurable LLM provider (Google Gemini or OpenAI-compatible APIs), and verifies every cited section against SQLite before persistence or display.

> **Legal Scope Notice:** NIYAM is a statutory text research tool, not legal counsel. Automated citation verification checks that cited provision IDs exist in SQLite and appear in retrieved evidence; human legal verification remains essential.

---

# CEHPOINT Reviewer Quick Start

This source-only package (`NIYAM-CEHPOINT-SOURCE.zip`) contains application source code, dependency manifests, installation scripts, and documentation only — **no installed packages, no statutory PDF datasets, no evaluation fixtures/reports, and no downloaded model weights.**

### Installation Steps

1. Extract `NIYAM-CEHPOINT-SOURCE.zip` to a local folder (Windows 10/11).
2. Open **PowerShell** in the extracted project root (`NIYAM-CEHPOINT-SOURCE/`).
3. Verify Python 3.10+ (`python --version`).
4. Verify Node.js matches Vite `8.1.7` requirements (`^20.19.0 || >=22.12.0`): `node -v` and `npm -v`.
5. Run the non-destructive installer (creates `.venv`, installs Python and npm dependencies, downloads & validates the 4 official Indian statutory PDFs from approved `.gov.in` / `.nic.in` sources, runs DB migrations, and builds FTS5 + ChromaDB indexes):

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
   ```

6. Open `.env`:

   ```powershell
   notepad .env
   ```

7. Add your own Google Gemini API key:

   ```env
   GEMINI_API_KEY=YOUR_API_KEY
   ```

8. Enable restricted reviewer demo access (disabled by default):

   ```env
   NIYAM_DEMO_MODE=true
   ```

9. Save and close `.env`.
10. Start the backend and frontend processes:

    ```powershell
    .\start.ps1
    ```

11. Open **`http://localhost:3000`** in your browser (use `localhost`, not `127.0.0.1` or a LAN IP, so HTTP-only session cookies and CORS match).
12. Click **"Continue as Reviewer"** on the **Reviewer Demo Access** panel.

> **No password required in demo mode.** When `NIYAM_DEMO_MODE=true`, clicking **Continue as Reviewer** calls `POST /api/auth/demo-login`, which creates/retrieves a single least-privilege `associate` account (`reviewer_demo`) using an unguessable discarded random hash and issues a standard HTTP-only session cookie + CSRF token. Live AI answer generation requires a valid `GEMINI_API_KEY`; statutory library browsing, document inspection, and local retrieval can be explored independently where supported.

---

### Page-by-Page Reviewer Walkthrough

**1. Research — `/`**
- Main cited legal research interface.
- Ask statutory questions and inspect structured answers, retrieved evidence passages, verified canonical citations (with PDF page spans), and the full **Retrieval Trace** (`exact_identifier`, `fts5`, `semantic`, and `rrf` fusion).
- Demonstrates honest refusal handling and closest candidate provisions when evidence is insufficient or out of scope.
- **Sample answerable question:**
  > *"What compensation liability applies under Section 43A of the Information Technology Act, 2000 when a body corporate fails to protect sensitive personal data?"*
- **Sample refusal question:**
  > *"What are the penalties under Section 999 of the Indian Penal Code?"*
- Expected observations: the answerable question retrieves statutory evidence (including Section 43A of the IT Act, 2000) and, when `GEMINI_API_KEY` is configured, returns a structured answer with verified citations; the refusal question falls outside the indexed statutory corpus and should refuse honestly instead of inventing a penalty.

**2. Statutory Library — `/sources`**
- Browse the four official statutory instruments (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`) downloaded during installation.
- Navigate Parts, Chapters, Sections, and Rules.
- Search by provision number or topic and inspect original statutory text with PDF page provenance.

**3. Ingestion — `/ingestion`**
- Upload a sample `.pdf` or `.html` document (max 25 MB) or inspect official corpus ingestion status and warnings.
- Custom uploads are strictly isolated to the uploading user (`private` visibility by default).
- **Do not upload confidential legal documents** in the shared reviewer demo environment.

**4. Matters — `/matters`**
- Create a research matter to organize client/project legal research.
- Review workspace structure and matter membership according to your role permissions.

**5. Threads — `/threads`**
- Revisit saved research conversations.
- Inspect pinned statutory provisions and answers.
- Open printable research note views directly from any thread.

**6. Print Views — `/threads/$threadId/print` & `/matters/$matterId/print`**
- Print-ready views for exporting clean **Thread Research Notes** and **Matter Research Notes** (via browser Print / Save as PDF).

**7. LLM Settings & Usage — `/settings`**
- Inspect active provider (`gemini` default), model (`gemini-2.5-flash`), timeout, and masked API key (actual key values are never exposed).
- Review persisted real usage and latency metrics (`llm_usage_logs`).

**8. Evaluation — `/evaluation`**
- Displays evaluation modes (`retrieval_only`, `selected_cases`, `full_answer`) and explains how `overall_citation_accuracy` and the CEHPOINT >= 80% target are measured.
- **Honest package note:** Evaluation fixture datasets (`backend/tests/fixtures/`) and previously generated reports (`reports/`) are intentionally excluded from the CEHPOINT source-only ZIP. Re-running benchmark/evaluation suites requires supplying those fixture datasets separately.

**9. Authentication & Roles — `/login`, `/setup`, `/admin/users`**
- In reviewer demo mode (`NIYAM_DEMO_MODE=true`), the demo reviewer account has strictly **`associate`** privileges.
- Administrator-only routes (`/admin/users`) and Administrator-only APIs (`/api/auth/users`, `/api/ingestion/run`, `/api/retrieval/reindex`) remain restricted (`403 Forbidden`).
- First-run Administrator setup (`/setup`, `POST /api/auth/setup`) is disabled while `NIYAM_DEMO_MODE=true` so no one can claim Administrator access on a demo instance, and remains unchanged when `NIYAM_DEMO_MODE=false`.
- After signing in as the reviewer, a persistent warning banner displays: *"Reviewer Demo Account — Shared assessment environment. Please do not upload confidential documents."*

---

### Technical Architecture Overview

- **Frontend:** React 19, TypeScript, TanStack Start / Router, TanStack Query, Vite `8.1.7`, Tailwind CSS v4, Radix UI.
- **Backend:** Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2 (`uvicorn`).
- **Structured Storage:** SQLite (`storage/niyam.db`) with WAL-friendly pragmas, foreign keys, and tracked forward-only migrations (`0001`..`0008`).
- **Lexical Retrieval:** SQLite FTS5 (`sections_fts` + `chunks_fts`) plus exact section/rule identifier lookup.
- **Semantic Retrieval:** ChromaDB (`storage/chroma/`) with local `sentence-transformers/all-MiniLM-L6-v2` embeddings.
- **Fusion:** Reciprocal Rank Fusion (RRF) combining exact, lexical, and semantic rankings.
- **Generation:** Configurable LLM provider via `google-genai` (Gemini default) or OpenAI-compatible APIs (`openai`).
- **Verification & Safety:** `verify_citations()` checks existence and retrieval provenance; `verify_claims_support()` tracks per-claim citation linkage; refusal logic rejects out-of-scope or unsupported queries.
- **Security & Auth:** Argon2id password hashing, HTTP-only `SameSite=Lax` session cookies, `X-CSRF-Token` validation, `Origin`/`Referer` checks, IP-based rate limiting, HTML sanitization, and SSRF protections.

---

### Limitations

- Windows 10/11 is required for the provided PowerShell installer (`install.ps1`), launcher (`start.ps1`), and stop script (`stop.ps1`).
- Internet connectivity is required during initial setup to install Python/npm packages, download the 4 official statutory PDFs from `.gov.in` / `.nic.in`, and fetch the embedding model weights (`sentence-transformers/all-MiniLM-L6-v2`) when first needed.
- A valid `GEMINI_API_KEY` (or configured OpenAI-compatible provider) is required for live AI answer generation.
- The 4 official statutory PDFs are **not bundled** in `NIYAM-CEHPOINT-SOURCE.zip`; they are downloaded and validated during installation.
- Embedding model weights are **not bundled** in `NIYAM-CEHPOINT-SOURCE.zip`; they are downloaded on first index/use.
- Evaluation datasets (`backend/tests/fixtures/`), historical reports (`reports/`), and audit documents are **not bundled** in `NIYAM-CEHPOINT-SOURCE.zip`.
- NIYAM is a statutory text research aid, **not legal advice**.

---

### Creating the CEHPOINT Source-Only ZIP

```powershell
.\.venv\Scripts\python.exe scripts\package_cehpoint_source.py
```

Outputs `dist/NIYAM-CEHPOINT-SOURCE.zip`, `dist/NIYAM-CEHPOINT-SOURCE.sha256`, and `dist/NIYAM-CEHPOINT-SOURCE-MANIFEST.json` with secret scanning and archive verification.

---

## 1. Key Capabilities (`v1.0.0`)

- **Authenticated Multi-User & Role Isolation:** Argon2id password hashing, HTTP-only session cookies, `X-CSRF-Token` + `Origin` checks, sliding-window login rate limiting, closed self-registration, one-time first-run Administrator initialization (`/setup`), and Administrator user management (`/admin/users`).
- **Four Primary Official Indian Statutory Instruments:** Pre-verified Government PDFs (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`) parsed into `209` provisions and `237` section-aware chunks with PDF page provenance.
- **Custom PDF / HTML Ingestion & Official HTTPS URL Import:** Authorized upload (`POST /api/documents/upload`) and official `.gov.in` / `.nic.in` HTTPS import (`POST /api/documents/import-url`) with HTML script/attribute sanitization, SSRF private-IP DNS blocking, automatic FTS5 + ChromaDB indexing, and private upload isolation.
- **Hybrid Legal Retrieval & RRF Fusion:** Combines exact section/rule identifier detection, SQLite FTS5 (`sections_fts` + `chunks_fts`), and local ChromaDB dense vector search (`sentence-transformers/all-MiniLM-L6-v2`) with Reciprocal Rank Fusion.
- **Citation Verification & Honest Refusal:** Rejects unverified or unretrieved citations (`verify_citations()`), computes per-claim support (`verify_claims_support()`), and returns closest relevant candidate provisions instead of hallucinating when evidence is inadequate or out of scope.
- **Matter Workspaces, Threads, Pinning & Printable Notes:** Organize private research threads inside legal matters (`/matters`), pin answers and statutory provisions (`/threads`), and export clean printable research briefs (`/threads/$threadId/print`, `/matters/$matterId/print`).
- **Configurable LLM Providers & Telemetry:** Supports `gemini`, `openai_compatible`, and `local_openai` via `.env`, masks secrets on `/settings`, and persists real usage metrics (`llm_usage_logs`) without fabricating zero token counts.
- **Reproducible 40-Question Evaluation Suite:** Supports `retrieval_only`, `selected_cases`, and `full_answer` (computing `overall_citation_accuracy` and checking the CEHPOINT >= 80% target without polluting user threads), plus JSON/CSV exports on `/evaluation`.

---

## 2. System Architecture

| Layer                  | Technologies                                                                                 | Address / Path                        |
| :--------------------- | :------------------------------------------------------------------------------------------- | :------------------------------------ |
| **Frontend UI**        | React 19, TypeScript, TanStack Start/Router, TanStack Query, Vite, Tailwind CSS v4, Radix UI | `http://localhost:3000` (`src/`)      |
| **Backend API**        | Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (WAL + `PRAGMA foreign_keys=ON`)    | `http://127.0.0.1:8000` (`backend/`)  |
| **Document Parsing**   | PyMuPDF (`pymupdf`), BeautifulSoup4 (`bs4` + `lxml`)                                         | `backend/app/services/ingestion/`     |
| **Hybrid Search**      | SQLite FTS5, `sentence-transformers/all-MiniLM-L6-v2`, ChromaDB, RRF                         | `backend/app/services/retrieval/`     |
| **LLM Providers**      | Google Gen AI SDK (`google-genai`), OpenAI Python SDK (`openai`)                             | `backend/app/services/generation/`    |
| **Database & Indexes** | Tracked migrations `0001`..`0008` in SQLite; local Chroma collection                         | `storage/niyam.db`, `storage/chroma/` |

Frontend and backend run as separate local processes. Browser code communicates with the backend via `VITE_API_BASE_URL` (`http://127.0.0.1:8000/api`) with `credentials: "include"` and never receives API keys.

---

## 3. Statutory Corpus

| ID                | Title                                                                                                    | Document Type | Preloaded Pages / Provisions                                                    |
| :---------------- | :------------------------------------------------------------------------------------------------------- | :------------ | :------------------------------------------------------------------------------ |
| `IT_ACT_2000`     | Information Technology Act, 2000                                                                         | Act           | 44 PDF pages                                                                    |
| `DPDP_ACT_2023`   | Digital Personal Data Protection Act, 2023                                                               | Act           | 21 PDF pages                                                                    |
| `SPDI_RULES_2011` | IT (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011 | Rules         | 5 PDF pages                                                                     |
| `DPDP_RULES_2025` | Digital Personal Data Protection Rules, 2025                                                             | Rules         | 41 PDF pages (English statutory pages parsed; Hindi pages skipped with warning) |

All custom user-uploaded PDFs/HTMLs are stored separately under `data/uploads/<DOC_ID>/` with UUID document identifiers and private visibility by default.

---

## 4. Prerequisites (Windows)

- **OS:** Windows 10 / 11 with PowerShell 5.1+
- **Python:** 3.10 or 3.11+ (`python --version`)
- **Node.js & npm:** Node `^20.19.0 || >=22.12.0` (required by Vite `8.1.7` in `package-lock.json`; verify with `node -v`, `npm -v`)
- **Disk Space:** At least 2 GB free for `.venv`, `node_modules`, and the local embedding model
- **LLM API Key (Optional for offline browsing/retrieval; required for live answer generation):** Google Gemini key (`GEMINI_API_KEY`) or an OpenAI-compatible key (`LLM_API_KEY` + `LLM_BASE_URL`)

---

## 5. One-Command Automated Installation

From the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
```

Or double-click / run `install.bat`.

What `install.ps1` does (non-destructively):

1. Validates PowerShell, Python `>=3.10`, Node.js, npm, required project files, and free disk space.
2. Creates/reuses a dedicated `.venv` (unless an active `$env:VIRTUAL_ENV` exists or `-UseGlobalPython` is explicitly passed) and installs `backend\requirements.txt`.
3. Runs `npm ci` when `node_modules` is absent.
4. Creates `.env` from `.env.example` **only if `.env` does not exist** (never overwrites existing API keys).
5. Verifies the 4 official PDFs in `data/raw/`, applies forward-only DB migrations (`0001`..`0008`), bootstraps/verifies the SQLite corpus, and synchronizes FTS5 + ChromaDB.

Verify health without reinstalling packages:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -CheckOnly
```

---

## 6. Configuration (`.env`)

Copy `.env.example` to `.env` if needed and set your LLM key on the server side only:

```env
# Backward-compatible Gemini configuration (default)
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# Optional generic override / OpenAI-compatible / Local OpenAI server
# LLM_PROVIDER=openai_compatible
# LLM_BASE_URL=https://api.openai.com/v1
# LLM_API_KEY=
# LLM_MODEL=gpt-4o-mini
# LLM_TIMEOUT_SECONDS=60

# Local database, uploads, vector store & security
DATABASE_URL=sqlite:///./storage/niyam.db
CHROMA_PERSIST_DIR=storage/chroma
UPLOAD_DIR=data/uploads
ENABLE_LAN_CORS=false
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

---

## 7. Launching & Stopping NIYAM

### Recommended (One-Command Launch)

```powershell
.\start.ps1
```

Then open **`http://localhost:3000`** in your browser. To stop both processes cleanly:

```powershell
.\stop.ps1
```

### Manual Launch (Two Terminals)

Terminal 1 (Backend):

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2 (Frontend):

```powershell
npm run dev -- --port 3000
```

> **Important Browser Origin Note:** Always access the UI via **`http://localhost:3000`** (not `http://192.168.x.x:3000`), so HTTP-only cookies and loopback CORS (`ENABLE_LAN_CORS=false`) match cleanly.

---

## 8. First-Run Setup, Authentication & User Isolation

1. On a fresh database, visiting `http://localhost:3000` redirects automatically to `/setup`.
2. Create the initial **Administrator** account (minimum 10-character password). Any legacy pre-auth threads or answers in migrated databases are assigned to this first administrator — never exposed publicly.
3. Once created, `/api/auth/setup` permanently locks (`409 setup_already_completed`).
4. Sign in at `/login`, change passwords from the top-right user menu, or visit `/admin/users` (Administrators only) to create/disable Associate accounts.
5. Associates only see their own private threads, private uploads, assigned matters, and personal LLM usage logs.

---

## 9. Using NIYAM's Core Workspaces

- **Research (`/`):** Filter by Matter and Thread, run statutory queries, inspect Retrieval Trace (`exact_identifier`, `fts5`, `semantic`, `rrf`), inspect verified canonical citations and PDF page spans, view Closest Candidate Provisions when NIYAM refuses, and pin answers or sections.
- **Matters (`/matters`):** Create client/project legal matters, add team members, jump to matter-filtered threads, and generate printable Matter Research Notes (`/matters/<id>/print`).
- **Threads (`/threads`):** Revisit saved research sessions, manage pinned answers/provisions, and export printable Thread Notes (`/threads/<id>/print`).
- **Statutory Library (`/sources`):** Browse hierarchical Parts, Chapters, Sections, Rules, and Schedules across the 4 official instruments plus any uploaded documents you own, and search provisions across all accessible acts (`GET /api/library/search`).
- **Ingestion & Custom Upload (`/ingestion`):** Re-verify the 4 official sources or upload new `.pdf`/`.html` files (max 25 MB) or import from official `.gov.in`/`.nic.in` HTTPS URLs. Unnumbered documents persist honestly as `needs_review`.
- **LLM Settings & Usage (`/settings`):** Inspect validated provider settings (with masked API keys) and view persisted token counts (`null` if omitted by provider), latency, and error categories.
- **Evaluation (`/evaluation`):** Inspect dataset cases, trigger `retrieval_only`, `selected_cases`, or `full_answer` runs, compare runs cleanly, and export JSON/CSV reports.

---

## 10. Running Evaluation & Preparing the Day 5 Legal Audit

Validate the 40-question evaluation dataset:

```powershell
python scripts\validate_day3_evaluation_set.py
```

Run reproducible retrieval evaluation (`40` questions, zero LLM cost):

```powershell
python scripts\run_evaluation.py --mode retrieval-only
```

Run full-answer evaluation (requires live configured LLM provider):

```powershell
python scripts\run_evaluation.py --mode full-answer
```

Generate the 20-question Day 5 manual legal review worksheet (`human_review.status` remains strictly `pending` until a human reviews each item):

```powershell
python scripts\prepare_day5_audit_worksheet.py
```

### Citation Accuracy Interpretation

- **`retrieval_only` mode** measures retrieval quality (`Primary Recall@5`, `Primary Recall@8`, `MRR`, `nDCG@5`) and refusal accuracy. It **does not** generate LLM answers, so `citation_existence_rate` and `overall_citation_accuracy` are reported as `null` / `N/A`.
- **`full_answer` mode** executes real LLM generation over answerable cases, validates every cited `section_id` against SQLite, verifies relevance against expected primary/secondary provisions, and checks per-claim citation linkage. To meet the **CEHPOINT >= 80% citation accuracy target**, a citation must both exist in the corpus and support a relevant statutory claim (`overall_citation_accuracy`).

---

## 11. Running Automated Tests

Backend tests (use `-c backend\pytest.ini`):

```powershell
python -m pytest -c backend\pytest.ini backend\tests -v
```

Frontend tests, TypeScript check, ESLint, and production build:

```powershell
npm test
npx tsc --noEmit
npm run lint
npm run build
```

---

## 12. Logs, Backup & Recovery, and Troubleshooting

- **Application & Usage Logs:** Runtime stdout/stderr logs started via `start.ps1` write to `storage\backend.stdout.log`, `storage\backend.stderr.log`, `storage\frontend.stdout.log`, and `storage\frontend.stderr.log`. LLM token counts (`null` when omitted by a provider), latency (`retrieval_latency_ms`, `generation_latency_ms`, `total_latency_ms`), and redacted error categories persist in `llm_usage_logs` and appear on `/settings`.
- **Backup & Recovery:** Stop NIYAM (`.\stop.ps1`), then copy `storage\niyam.db`, `data\uploads\`, `reports\`, and `.env` (stored securely) to backup storage. `storage\chroma\` is a derived cache and can always be rebuilt from SQLite using `POST /api/retrieval/reindex`.
- **Troubleshooting:**
  - _Backend appears offline in browser:_ Always open `http://localhost:3000` (not `192.168.x.x:3000`) so HTTP-only cookies and loopback CORS (`ENABLE_LAN_CORS=false`) match cleanly.
  - _Gemini `429` or `503` errors during 40-question evaluation:_ Re-run `python scripts\run_evaluation.py --mode full-answer --delay-seconds 5` or configure an OpenAI-compatible provider via `.env`.

---

## 13. Security, Deployment, Release Packaging & Uninstallation

- See `docs/SECURITY.md` for full threat-model boundaries, Argon2id/CSRF/Origin details, HTML sanitization, and SSRF protections, and `docs/DAY5_DEPLOYMENT_GUIDE.md` for private on-premises deployment behind a TLS reverse proxy.
- Build a clean distribution archive (excludes `.env`, `storage/`, `data/uploads/`, `.venv/`, `node_modules/`, and `.db` files):
  ```powershell
  python scripts\package_release.py
  ```
  Outputs `dist/NIYAM-v1.0.0.zip`, `dist/NIYAM-v1.0.0.sha256`, and `dist/RELEASE_MANIFEST.json`.
- Safe uninstall (preserves `.env`, `storage/`, `data/uploads/`, and `reports/` unless `-RemoveUserData` is explicitly passed):
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File uninstall.ps1
  ```
