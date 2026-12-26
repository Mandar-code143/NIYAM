# NIYAM — Cited Legal Research Assistant for Indian IT & Data Protection Law (`v1.0.4`)

**NIYAM** is a local-first, role-isolated AI statutory legal research workstation for law-firm associates working on Indian Information Technology and Data Protection law. Every research response retrieves statutory provisions using hybrid search (exact statutory identifier detection + SQLite FTS5 + local ChromaDB dense vector search fused via Reciprocal Rank Fusion), generates evidence-grounded answers using a configurable LLM provider (Google Gemini default or OpenAI-compatible APIs), and verifies every cited section against SQLite before persistence or display.

> **Legal Scope Notice:** NIYAM is a statutory text research aid, **not legal counsel**. Automated verification checks that cited provision IDs exist in SQLite and appeared in retrieved evidence; human legal verification remains essential.

---

## 1. Problem Statement & Supported Legal Scope

Law-firm associates researching Indian IT and data-protection obligations need exact statutory provisions, PDF page provenance, and honest refusals when evidence is missing — not unsupported paraphrases.

### Registered Official Statutory Corpus

The source-only ZIP does **not** bundle PDF files; `install.ps1` downloads and validates all registered official sources from `.gov.in` / `.nic.in` into `data/raw/`.

- **Registered official sources:** `8` | **Downloaded & SHA-256-verified:** `8` | **Parsed & searchable:** `8` (`5` structured Acts/Rules + `3` unsegmented Gazette notifications/amendment marked `needs_review`) | **Unverified metadata only (`NOT indexed`):** `2`.

| Document ID | Official Title | Type | Parse Status | Source Version & Verified SHA-256 | Local Runtime File |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `IT_ACT_2000` | Information Technology Act, 2000 | Act | `parsed` | India Code (*As on 27 June 2025*); `003b3218…d529` | `data/raw/IT_ACT_2000.pdf` |
| `DPDP_ACT_2023` | Digital Personal Data Protection Act, 2023 | Act | `parsed` | Gazette No. 25 (11 Aug 2023); `4deb2398…7d15`; phased status tracked via `G.S.R. 843(E)` | `data/raw/DPDP_ACT_2023.pdf` |
| `SPDI_RULES_2011` | IT (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011 | Rules | `parsed` | G.S.R. 313(E) (11 Apr 2011); `de9a36eb…be4a2` | `data/raw/SPDI_RULES_2011.pdf` |
| `DPDP_RULES_2025` | Digital Personal Data Protection Rules, 2025 | Rules | `parsed` | G.S.R. 846(E) (13 Nov 2025, English pp. parsed); `eabc7d05…aa08` | `data/raw/DPDP_RULES_2025.pdf` |
| `IT_INTERMEDIARY_RULES_2021` | IT (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021 | Rules | `parsed` (`23` rules) | MeitY consolidated `[updated as on 10.02.2026]` with corrigenda dated `26.02.2026` (`G.S.R. 148(E)`); `a4c1a468…2c9d` | `data/raw/IT_INTERMEDIARY_RULES_2021.pdf` |
| `IT_INTERMEDIARY_AMENDMENT_2026` | IT (Intermediary Guidelines) Amendment Rules, 2026 (`G.S.R. 120(E)`) | Amendment Rules | `needs_review` | G.S.R. 120(E) (10 Feb 2026, English pp. 8–12); `68505940…18e3` | `data/raw/IT_INTERMEDIARY_AMENDMENT_2026.pdf` |
| `IT_INTERMEDIARY_CORRIGENDUM_2026` | Corrigendum to IT (Intermediary Guidelines) Amendment Rules, 2026 (`G.S.R. 148(E)`) | Notification | `needs_review` | G.S.R. 148(E), Issue No. 142 (26 Feb 2026, English p. 2); `f487995c…fdf0` | `data/raw/IT_INTERMEDIARY_CORRIGENDUM_2026.pdf` |
| `DPDP_COMMENCEMENT_2025` | DPDP Act, 2023 Commencement Notification (`G.S.R. 843(E)`) | Notification | `needs_review` | Gazette No. 757 (13 Nov 2025, English p. 2); `6df25cd8…98e5` | `data/raw/DPDP_COMMENCEMENT_2025.pdf` |

> **Scope & Currency Note:** NIYAM does **not** claim complete coverage of all Indian IT or data-protection law, nor does it guess commencement dates. Aggregate section-level phased commencement rows from **`G.S.R. 843(E)`** are populated into `legal_status` and exposed on `GET /api/sections/{section_id}`:
> - **Phase 1 (`2025-11-13`):** `S.2`, `S.18–26`, `S.35`, `S.38–43` (`in_force`); `S.1(2)` (`S.1` stays `partially_in_force` — never auto-promoted); `S.44(1),(3)` (`S.44` partial until `2027-05-13`).
> - **Phase 2 (`2026-11-13`):** `S.6(9)` and `S.27(1)(d)` (`S.6` and `S.27` transition `not_yet_in_force` → `partially_in_force`).
> - **Phase 3 (`2027-05-13`):** `S.3–5`, `S.6(1)–(8),(10)`, `S.7–17`, `S.27` (remaining), `S.28–34`, `S.36–37`, `S.44(2)` (`S.6`, `S.27`, and `S.44` transition to aggregate `in_force` on `2027-05-13`).
>
> **Unverified supporting metadata (`metadata_only_unverified` — NOT indexed as searchable corpus text):**
> - **Corrigendum to DPDP Rules, 2025 (`G.S.R. 892(E)`, Dec 2025)** — direct PDF URL not exposed on static HTML.
> - **IT Act, 2000 post-June 2025 amendments/corrigenda** (registered compilation header states *As on the 27th June, 2025*).
>
> Reviewers can upload additional PDF/HTML documents privately via `/ingestion`.

---

## 2. System Requirements & Measured Disk Footprint

- **OS:** Windows 10 / 11 with PowerShell 5.1+ (provided `install.ps1`, `start.ps1`, `stop.ps1` target Windows).
- **Python:** **`3.10.11`** verified with full resolved `backend\constraints.tested-py310.txt` (`131` packages). Other 3.10+ versions install bounded ranges from `backend\requirements.txt` (unpinned/unverified outside 3.10.11).
- **Node.js & npm:** **`^20.19.0 || >=22.12.0`** (required by Vite `8.1.7` in `package-lock.json`; Node 18, 19, 20.18, 21, and 22.11 are rejected by `install.ps1`). Tested with **Node `v24.17.0`**.
- **Network (initial setup):** Internet access required to install Python/npm packages, download the registered official statutory PDFs from `.gov.in` / `.nic.in`, download the pinned 40-question evaluation dataset from `raw.githubusercontent.com`, and fetch the local embedding model (`sentence-transformers/all-MiniLM-L6-v2`) on first index/use.
- **LLM API Key (optional for browsing/retrieval/retrieval-only evaluation; required for live AI answers & full-answer evaluation):** Google Gemini (`GEMINI_API_KEY`) or an OpenAI-compatible / local OpenAI endpoint.

### Measured Installed Disk Usage (Development Reference)

Measured directly on the tested Windows workstation for the full 8-instrument corpus (**`1,672.96 MiB` = `1.634 GiB` binary / `1.754 GB` decimal** — over `4.24 GB` below CEHPOINT's 6 GB review limit):

| Component | MiB (`1024² B`) | Decimal GB (`10⁹ B`) | Binary GiB (`1024³ B`) |
| :--- | ---: | ---: | ---: |
| `.venv/` (PyTorch, ChromaDB, sentence-transformers, FastAPI, etc.) | `1,290.98 MiB` | `1.354 GB` | `1.261 GiB` |
| `node_modules/` (installed via `npm ci`) | `272.70 MiB` | `0.286 GB` | `0.266 GiB` |
| Hugging Face cache (`sentence-transformers/all-MiniLM-L6-v2`) | `87.34 MiB` | `0.092 GB` | `0.085 GiB` |
| `storage/` (SQLite DB + ChromaDB + runtime eval dataset + logs) | `11.49 MiB` | `0.012 GB` | `0.011 GiB` |
| `data/raw/` (8 registered official PDFs) | `7.20 MiB` | `0.008 GB` | `0.007 GiB` |
| `.output/` (optional production Vite/Nitro build) | `3.25 MiB` | `0.003 GB` | `0.003 GiB` |
| **Total measured footprint** | **`1,672.96 MiB`** | **`1.754 GB`** | **`1.634 GiB`** |

*(Total exact bytes: `1,754,229,696`. Exact figures vary slightly across OS/wheel caches.)*

---

## 3. Quick Start — Clean Installation from Source-Only ZIP

1. Extract `NIYAM-CEHPOINT-SOURCE.zip` and open **PowerShell** inside `NIYAM-CEHPOINT-SOURCE/`.
2. Check prerequisites:

   ```powershell
   python --version
   node -v
   npm -v
   ```

3. Run the non-destructive installer:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
   ```

   **What `install.ps1` does:**
   - Validates PowerShell 5.1+, Python 3.10+, Node `^20.19.0 || >=22.12.0`, npm, required project files, and free disk space.
   - Creates/reuses `.venv` and installs `backend\requirements.txt` constrained by `backend\constraints.tested-py310.txt` (`131` resolved packages) on Python `3.10`.
   - Runs `npm ci` from `package-lock.json` when `node_modules` is absent.
   - Creates `.env` from `.env.example` **only if missing** (never overwrites an existing `.env`).
   - Runs `scripts\bootstrap_install.py` (strict mode: exits nonzero if any mandatory resource fails or is degraded; missing optional `GEMINI_API_KEY` emits a warning only) to:
     - Download and validate all registered official PDFs into `data\raw\` (HTTPS/official-host allowlist, PDF signature, SHA-256).
     - Apply forward-only SQLite migrations (`0001`..`0008`) to `storage\niyam.db`.
     - Parse & ingest the registered statutory/notification documents, populate verified DPDP phased commencement `legal_status` rows from `G.S.R. 843(E)`, and synchronize SQLite FTS5 (`sections_fts`, `chunks_fts`).
     - Download `sentence-transformers/all-MiniLM-L6-v2` (if needed) and synchronize ChromaDB (`storage\chroma\`).
     - Download and SHA-256-verify the runtime 40-question evaluation dataset into `storage\evaluation\day3_legal_evaluation_40.json`.

   Verify installation health without reinstalling packages:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -CheckOnly
   ```

4. Configure `.env`:

   ```powershell
   notepad .env
   ```

   Set your Gemini key and enable reviewer demo access:

   ```env
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=YOUR_API_KEY
   GEMINI_MODEL=gemini-2.5-flash
   NIYAM_DEMO_MODE=true
   ```

   Save and close Notepad. (Leave `COOKIE_SECURE=false` and `ENABLE_LAN_CORS=false` for local `http://localhost:3000` testing.)

5. Start both services:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
   ```

   `start.ps1` verifies `.venv`, `node_modules`, and port availability (`8000` / `3000`), automatically builds the standalone Node.js frontend (`NITRO_PRESET=node-server`) when missing or stale (avoiding the Vite 8 / Node 24 dev-SSR hang on Windows), starts FastAPI (`127.0.0.1:8000`) and Nitro Node (`localhost:3000`), polls both for readiness (60s window / 10s per SSR request, exiting nonzero and cleaning up only its own child processes if either fails), and writes logs to `storage\backend.*.log` and `storage\frontend.*.log`. *(Pass `-DevMode` only if you specifically want `vite dev` HMR, or `-RebuildFrontend` after frontend edits.)*

6. Open **`http://localhost:3000`** in your browser. *(Always use `http://localhost:3000` — not `127.0.0.1:3000` or a LAN IP — so HTTP-only cookies and loopback CORS match.)*

7. Click **"Continue as Reviewer"** on the **Reviewer Demo Access** panel.

8. Stop both services cleanly when finished:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1
   ```

### Alternative: Linux / macOS One-Command Install & Docker (CPU-Only — Stays Under 2 GB)

Run the dedicated CPU-only Linux/macOS installer so `pip` never pulls multi-GB NVIDIA CUDA wheels (keeps total disk usage well under CEHPOINT's 6 GB limit):

```bash
chmod +x install.sh start.sh
./install.sh
# Edit .env to set GEMINI_API_KEY and NIYAM_DEMO_MODE=true
./start.sh
```

Or build and run with Docker (CPU-only PyTorch, multi-stage Node 22 + Python 3.10-slim):

```bash
docker build -t niyam:latest .
docker run --rm -p 3000:3000 -p 8000:8000 --env-file .env niyam:latest
```

*(If any single official `.gov.in` host experiences TLS/SSL issues such as `egazette.gov.in`, `download_service.py` retries once with `certifi` while keeping TLS verification enabled, and `bootstrap_install.py` continues ingesting all other valid PDFs in `degraded` mode instead of leaving 0 provisions.)*

### Alternative Manual Launch on Windows (Two Terminals)

Terminal 1 (Backend):
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2 (Frontend — standalone Node.js server build):
```powershell
$env:NITRO_PRESET = "node-server"
npm run build
$env:PORT = "3000"; $env:HOST = "localhost"
node .output/server/index.mjs
```

---

## 4. Configuration Reference (`.env`)

All keys remain strictly server-side; browser code never receives API keys and communicates only via `VITE_API_BASE_URL` with `credentials: "include"`.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `gemini` | `gemini`, `openai_compatible`, or `local_openai` |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key (required for live Gemini answers) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `LLM_BASE_URL` | *(empty)* | Base URL for `openai_compatible` or `local_openai` (e.g. `https://api.openai.com/v1`) |
| `LLM_API_KEY` | *(empty)* | Generic API key override (optional for `local_openai`) |
| `LLM_MODEL` | `gemini-2.5-flash` | Generic model override |
| `LLM_TIMEOUT_SECONDS` | `45` | Request timeout (1–300 seconds) |
| `NIYAM_DEMO_MODE` | `false` | Opt-in restricted `associate` reviewer demo access (`true` for assessment review) |
| `DATABASE_URL` | `sqlite:///./storage/niyam.db` | SQLite database path |
| `CHROMA_PERSIST_DIR` | `storage/chroma` | Local ChromaDB vector store path |
| `UPLOAD_DIR` | `data/uploads` | Isolated user-uploaded PDF/HTML storage |
| `EVAL_FIXTURE_PATH` | `storage/evaluation/day3_legal_evaluation_40.json` | Runtime 40-question evaluation dataset path |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Local CPU embedding model |
| `ENABLE_LAN_CORS` | `false` | Set `true` only to allow private LAN origins |
| `COOKIE_SECURE` | `false` | Keep `false` on local HTTP; set `true` behind HTTPS reverse proxy |
| `VITE_API_BASE_URL` | `http://localhost:8000/api` | Browser API base URL |

---

## 5. Authentication & Roles (Demo Mode vs. Normal Mode)

- **Reviewer Demo Mode (`NIYAM_DEMO_MODE=true`):**
  - The `/login` page displays **Reviewer Demo Access** with a **"Continue as Reviewer"** button (no username or password required).
  - Clicking it calls `POST /api/auth/demo-login`, which idempotently provisions a single **`associate`** account (`reviewer_demo` / `reviewer.demo@local.invalid`) with a random discarded Argon2id hash (no hardcoded password anywhere).
  - First-run Administrator setup (`/setup` and `POST /api/auth/setup`) is **blocked (`403`)** while demo mode is enabled so no one can claim Administrator privileges.
  - `/admin/users` and Administrator-only APIs (`GET/POST/PATCH /api/auth/users`, `POST /api/ingestion/run`, `POST /api/retrieval/reindex`) return **`403 Forbidden`**.
  - After login, a persistent banner warns: *"Reviewer Demo Account — Shared assessment environment. Please do not upload confidential documents."*
  - Session cookies remain HTTP-only (`SameSite=Lax`), and `X-CSRF-Token`, `Origin` validation, and IP rate limiting remain active.
- **Normal Mode (`NIYAM_DEMO_MODE=false`, default):**
  - `POST /api/auth/demo-login` returns **`404`**, and no demo button appears.
  - On a fresh database, visiting `http://localhost:3000` redirects to `/setup` to create the initial **Administrator** account (minimum 10 characters, letters + digits). Once created, `/api/auth/setup` permanently locks (`409`).
  - Administrators manage Associate accounts at `/admin/users`. Associates see only their own private threads, private uploads, assigned matters, and personal LLM usage logs.

---

## 6. Page-by-Page Reviewer & Demonstration Walkthrough

Use this sequence to review every feature (and as a concise **5–8 minute demonstration** outline):

1. **Research (`/`)**
   - Filter by Matter/Thread and run an answerable statutory question:
     > *"What compensation liability applies under Section 43A of the Information Technology Act, 2000 when a body corporate fails to protect sensitive personal data?"*
   - Inspect the structured answer, verified citations (with PDF page provenance and source drawer), per-claim source-reference linkage, and **Retrieval Trace** (`exact_identifier`, `fts5`, `semantic`, `rrf`).
   - Run an out-of-scope refusal question:
     > *"What are the penalties under Section 999 of the Indian Penal Code?"*
   - Observe the honest refusal explaining why evidence is unavailable and closest candidate provisions clearly labeled as suggestions (not answers).
2. **Statutory Library (`/sources`)**
   - Browse the registered official legal instruments downloaded during installation across Parts, Chapters, Sections, Rules, Schedules, and Gazette notifications.
   - Search by section/rule identifier or keyword and inspect full statutory text with page provenance and official URL.
3. **Ingestion (`/ingestion`)**
   - Upload a sample `.pdf` or `.html` document (max 25 MB) or import from an official `.gov.in` / `.nic.in` HTTPS URL (SSRF private-IP DNS blocking + HTML script/event sanitization).
   - Custom uploads default to `private` ownership; unstructured documents persist honestly as `needs_review`. *(Do not upload confidential documents in shared demo mode.)*
4. **Matters (`/matters`)**
   - Create a legal research matter, inspect associated threads, and verify permission scoping.
5. **Threads (`/threads`) & Print Views**
   - Reopen persisted research conversations, pin answers or statutory provisions, and open printable research briefs at **`/threads/$threadId/print`** and **`/matters/$matterId/print`** (use browser Print / Save as PDF).
6. **LLM Settings & Usage (`/settings`)**
   - Inspect active provider, model, timeout, and masked API key (real secrets are never returned).
   - Review persisted `llm_usage_logs` (`prompt_tokens`, `completion_tokens`, `total_tokens` shown as `null`/unavailable when omitted by the provider — never fabricated zeros — plus retrieval/generation/total latency and redacted error categories).
7. **Evaluation (`/evaluation`)**
   - Inspect dataset ID, version, case count (`40`), and verified SHA-256.
   - Run `retrieval_only` (zero LLM quota), `selected_cases`, or `full_answer` (consumes API quota; isolated from user threads), compare runs, and export JSON/CSV reports.
8. **Admin Users (`/admin/users`)**
   - Verify it is restricted (`403`) for the Associate demo reviewer.

---

## 7. Runtime Evaluation Dataset Provisioning & Metrics

The validated 40-question evaluation dataset (`day3_legal_evaluation_40.json`, 6 categories: 8 exact identifier, 10 conceptual paraphrase, 8 cross-instrument, 6 definitions/schedules, 4 ambiguous, 4 out-of-scope) is **excluded from the source-only ZIP** and provisioned at runtime during `install.ps1`.

- **Pinned immutable source:** `https://raw.githubusercontent.com/Mandar-code143/Niyam-1/b629b1c960806cc6ddc1d583634b3cfa19dff571/backend/tests/fixtures/day3_legal_evaluation_40.json`
- **Expected SHA-256:** `5dee35f1a66ece1b9e3f619ff86f55c28ac8c0c48d2b5e6f981aee950913f869`
- **Runtime destination:** `storage/evaluation/day3_legal_evaluation_40.json` (29,528 bytes)
- **Generated reports:** `reports/evaluations/`

**Download / verify / recover manually:**
```powershell
.\.venv\Scripts\python.exe scripts\bootstrap_evaluation_data.py
.\.venv\Scripts\python.exe scripts\validate_day3_evaluation_set.py
```

**Run CLI evaluations:**
```powershell
# Retrieval-only (40 questions, zero LLM cost; citation accuracy reported as null / N/A)
.\.venv\Scripts\python.exe scripts\run_evaluation.py --mode retrieval-only

# Selected cases with optional LLM check
.\.venv\Scripts\python.exe scripts\run_evaluation.py --mode selected-cases --cases D3-001,D3-025 --include-llm

# Full-answer evaluation (consumes Gemini quota; checks CEHPOINT >= 80% target)
.\.venv\Scripts\python.exe scripts\run_evaluation.py --mode full-answer --delay-seconds 5
```

- **`retrieval_only`** measures `Primary Recall@5`, `Primary Recall@8`, `MRR`, `nDCG@5`, and refusal accuracy. Citation existence/accuracy is reported as **`null` / `N/A`** because no LLM answer was generated.
- **`full_answer`** invokes the configured LLM on non-refused cases, verifies every citation against SQLite and retrieved evidence, evaluates relevance against expected primary/secondary provisions, and computes `overall_citation_accuracy` against the **`>= 80%`** target.
- **Recorded evaluation benchmarks:**
  - **Current `retrieval_only` run (`eval_20261224T200314Z_c641a334`, `v1.0.4`, 8-instrument corpus `f12758c91980`, SHA-256 `5dee35f1a66e`):** `40/40` passed, `Primary Recall@5 = 0.9531`, `Primary Recall@8 = 1.0`, `MRR = 0.876`, `nDCG@5 = 0.8659`, `exact_id = 1.0`, `Correct Refusal Rate = 1.0`, `Citation Accuracy = null / N/A`.
  - **Historical `full_answer` run (`eval_20261222T144719Z_a54c3cd9`, `gemini-2.5-flash`):** `40/40` passed (`0` errors), `Citation Existence = 1.0` (`47/47`), `Overall Citation Accuracy = 89.36%` (exceeds `>= 80%` target). *(Historical pre-`v1.0.4` 4-document reference only; `.env` has no `GEMINI_API_KEY`, so `full_answer` was not re-run in `v1.0.4`.)*
- If the runtime dataset is missing or corrupted, `GET /api/evaluation/dataset` returns `404` / `422` with the exact recovery command, and `/evaluation` displays an unavailable banner instead of pretending 40 cases are loaded.

---

## 8. Running Automated Tests & Build Checks

Backend suite (run from the **repository root** — `backend/pytest.ini` also sets `pythonpath = . ..` so running inside `backend/` works too; `backend/tests/conftest.py` isolates tests from `NIYAM_DEMO_MODE=true` in `.env`, and uses synthetic fixtures under `tmp_path` so it runs cleanly without excluded repo fixtures):
```powershell
.\.venv\Scripts\python.exe -m pytest -c backend\pytest.ini backend\tests -v
```

Optional live paid Gemini integration test:
```powershell
$env:GEMINI_API_KEY="YOUR_API_KEY"
$env:RUN_LIVE_GEMINI_TESTS="1"
.\.venv\Scripts\python.exe -m pytest -c backend\pytest.ini backend\tests\test_gemini_integration_optional.py -v
```

Frontend tests, TypeScript check, ESLint, and production build:
```powershell
npm test
npx tsc --noEmit
npm run lint
npm run build
```

---

## 9. Architecture & Security Summary

- **Frontend:** React 19, TypeScript, TanStack Start / Router, TanStack Query, Vite `8.1.7`, Tailwind CSS v4, Radix UI.
- **Backend:** Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (foreign keys enabled, tracked migrations `0001`..`0008`).
- **Hybrid Retrieval:** Exact statutory identifier detection + SQLite FTS5 (`sections_fts`, `chunks_fts`) + local ChromaDB (`storage/chroma/`) dense vectors (`sentence-transformers/all-MiniLM-L6-v2`) fused via Reciprocal Rank Fusion (`rrf`).
- **Verification & Safety:** `verify_citations()` rejects missing, mismatched, unretrieved, or invalid-page citations; `verify_claims_support()` verifies source-reference linkage (not independent semantic legal entailment); prompt templates treat retrieved statutory text as untrusted data to resist prompt injection.
- **Security Controls:** Argon2id password hashing, HTTP-only session cookies, `X-CSRF-Token` validation, `Origin`/`Referer` allowlisting, sliding-window IP rate limiting, HTML tag/attribute/URI sanitization, and SSRF protection (HTTPS-only, official host allowlist, redirect hop validation, private/loopback/reserved IP DNS blocking).
- **Backup & Recovery:** Run `.\stop.ps1`, then copy `storage\niyam.db`, `storage\evaluation\`, `data\uploads\`, `reports\`, and `.env` (securely). `storage\chroma\` is a derived cache rebuildable via `POST /api/retrieval/reindex` (Administrator).
- **On-Premises Hardening:** If deploying internally for a team, build the frontend with `$env:NITRO_PRESET="node-server"; npm run build`, place FastAPI (`127.0.0.1:8000`) and `node .output/server/index.mjs` behind a TLS reverse proxy, set `COOKIE_SECURE=true`, `NIYAM_DEMO_MODE=false`, `ENABLE_LAN_CORS=false`, and restrict `CORS_ORIGINS` and NTFS permissions on `.env` and `storage\niyam.db`.

---

## 10. Logs, Troubleshooting & Building the Source-Only ZIP

- **Logs:** `storage\backend.stdout.log`, `storage\backend.stderr.log`, `storage\frontend.stdout.log`, `storage\frontend.stderr.log` (API keys are automatically redacted in app logs).
- **`vite dev` hangs or returns HTTP 500 on Windows / Node 24:** Use `.\start.ps1` (default mode runs the verified `NITRO_PRESET=node-server` build via `node .output/server/index.mjs`, responding in `< 200 ms` across all routes) instead of `vite dev`.
- **Evaluation dataset missing:** Run `.\.venv\Scripts\python.exe scripts\bootstrap_evaluation_data.py`.
- **Gemini `429` / `503` during full-answer evaluation:** Re-run with `--delay-seconds 5` or switch to an OpenAI-compatible provider in `.env`.
- **Backend appears offline:** Confirm you opened **`http://localhost:3000`** (not `127.0.0.1:3000` or LAN IP) and check `storage\backend.stderr.log`.
- **Safe uninstall** (preserves `.env`, `storage\`, `data\uploads\`, `reports\` unless `-RemoveUserData` is passed):
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
  ```
- **Rebuild CEHPOINT source-only ZIP** (outputs `dist\NIYAM-CEHPOINT-SOURCE.zip`, `.sha256`, and `-MANIFEST.json`):
  ```powershell
  .\.venv\Scripts\python.exe scripts\package_cehpoint_source.py
  ```

---

## 11. Known Limitations

- Windows 10/11 is required for the provided PowerShell lifecycle scripts (`install.ps1`, `start.ps1`, `stop.ps1`, `uninstall.ps1`).
- Internet access is required during first-time setup to install dependencies, download official PDFs, download the evaluation dataset, and fetch `sentence-transformers/all-MiniLM-L6-v2`.
- Live AI answer generation requires a valid `GEMINI_API_KEY` (or configured OpenAI-compatible endpoint).
- The registered corpus covers `8` official instruments (all `8` downloaded, SHA-256-verified, parsed, and searchable; `3` unsegmented Gazette notifications/amendment carry `needs_review`). Supporting items `G.S.R. 892(E)` (DPDP Rules corrigendum) and post-June 2025 IT Act amendments remain `metadata_only_unverified` and are not indexed.
- `verify_claims_support()` verifies citation-to-retrieved-evidence linkage, not independent semantic legal entailment; human legal review remains required.
- NIYAM is a statutory research aid, **not legal advice**.
