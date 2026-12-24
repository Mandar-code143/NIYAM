# Changelog

All notable changes to **NIYAM — Cited Statutory Legal Research Assistant** are documented in this file.

## [1.0.2] — 2026-12-24

### Added

- **Full Resolved Python 3.10 Dependency Constraints (`backend/constraints.tested-py310.txt`):**
  - Captured all `131` resolved direct and transitive Python package versions from the tested Python `3.10.11` virtual environment (`pip freeze --local`), and enforced `-c backend\constraints.tested-py310.txt` automatically inside `install.ps1` on Python 3.10.
- **Official Supporting Legal-Source Metadata (`source_registry.py`) & `LegalStatus` API Exposure:**
  - Updated `SUPPORTING_SOURCES` with verified MeitY references discovered on 2026-12-24: `DPDP_COMMENCEMENT_GSR_843E` (13 Nov 2025 phased commencement), `DPDP_RULES_CORRIGENDUM_GSR_892E` (Dec 2025), `IT_INTERMEDIARY_RULES_2021_CONSOLIDATED_2026`, `IT_INTERMEDIARY_AMENDMENT_GSR_120E_2026` (10 Feb 2026), `IT_INTERMEDIARY_CORRIGENDUM_GSR_148E_2026` (26 Feb 2026), and `IT_ACT_AMENDMENTS_PENDING_VERIFICATION` — all honestly tagged `metadata_only_unverified` until PDF bytes/SHA-256 are downloaded and parser-verified.
  - Wired the existing `LegalStatus` SQLite model into `GET /api/sections/{section_id}` (`SectionDetail.legal_status`), returning stored verified status (`in_force`, `not_yet_in_force`, etc.) or honest `status: "unverified"` when absent.
- **Final Audit Regression Tests (`backend/tests/test_release_audit_regressions.py`):**
  - Covers unified `EVAL_FIXTURE_PATH` resolution (including paths with spaces), `LegalStatus` API states, honest supporting-source metadata flags, strict bootstrap CLI exit codes, lockfile enforcement, `start.ps1`/`stop.ps1` hardening, and README consistency.

### Changed & Fixed

- **Central Evaluation Fixture Resolver (`evaluator.py`, `api/routes/evaluation.py`):**
  - Added `resolve_eval_fixture_path()` so `GET /api/evaluation/dataset` and `POST /api/evaluation/run` both resolve the exact same configured `EVAL_FIXTURE_PATH` (eliminating drift when customized).
- **Strict Bootstrap Exit Codes (`scripts/bootstrap_install.py`, `install.ps1`):**
  - Default bootstrap runs now exit **`1`** whenever status is `degraded` or `failed` (missing mandatory PDFs, DB, FTS5, embedding/ChromaDB, or 40-question evaluation dataset). Only explicit `--allow-degraded` exits `0` for diagnostics. Missing optional `GEMINI_API_KEY` remains a warning without blocking install.
- **Hardened Startup & Shutdown (`start.ps1`, `stop.ps1`):**
  - `start.ps1` validates project root, `.venv`, `node_modules`, port conflicts, early child exits, and both backend/frontend readiness, cleaning up only its own child processes and exiting `1` on failure.
  - `stop.ps1` handles malformed PID files safely and checks process names before terminating so recycled PIDs cannot kill unrelated applications.
- **Version, Disk-Unit & Documentation Consistency:**
  - Aligned version to **`1.0.2`** across `config.py`, `schemas.py`, `AuthContext.tsx`, `package_cehpoint_source.py`, `README.md`, and `CHANGELOG.md`.
  - Fixed README disk-usage units to show exact measured **MiB**, **GiB** (`1,024 MiB`), and decimal **GB** (`1,000,000,000 B`) totals (`1,664.66 MiB` = **`1.63 GiB`** / **`1.75 GB`** decimal).
  - Required `backend/constraints.tested-py310.txt` and `backend/tests/test_release_audit_regressions.py` in `scripts/package_cehpoint_source.py`.

## [1.0.1] — 2026-12-24

### Added

- **Restricted One-Click Reviewer Demo Access (`NIYAM_DEMO_MODE`):**
  - Added opt-in `NIYAM_DEMO_MODE=false` setting (`backend/app/config.py`, `.env.example`), `POST /api/auth/demo-login`, and `demo_mode` / `is_demo` fields on auth responses (`backend/app/database/schemas.py`).
  - Idempotently provisions a single least-privilege `associate` demo account (`reviewer_demo` / `reviewer.demo@local.invalid`) using an unguessable discarded random Argon2id password hash; fails closed (`403`) on unexpected role, username, email, or disabled state.
  - Preserves HTTP-only `SameSite=Lax` cookies, `X-CSRF-Token` validation, `Origin`/`Referer` checks, IP-based rate limiting, session rotation, and `403` protection on all Administrator-only APIs (`/api/auth/users`, `/api/ingestion/run`, `/api/retrieval/reindex`).
  - Disables first-run Administrator initialization (`/setup`, `POST /api/auth/setup` -> `403`) while `NIYAM_DEMO_MODE=true` and routes reviewers directly to `/login` with the **Reviewer Demo Access** / **Continue as Reviewer** panel and a shared-account warning banner. Normal mode (`NIYAM_DEMO_MODE=false`) is unchanged.
- **Runtime Evaluation Dataset Provisioning (`scripts/bootstrap_evaluation_data.py`):**
  - Downloads the validated 40-question evaluation dataset (`day3_legal_evaluation_40.json`) at install time into `storage/evaluation/day3_legal_evaluation_40.json` from the pinned immutable revision `b629b1c960806cc6ddc1d583634b3cfa19dff571`, verifying HTTPS host allowlist (`raw.githubusercontent.com`), DNS public-IP checks, bounded size, JSON schema, exact 40-case category distribution, and SHA-256 (`5dee35f1a66ece1b9e3f619ff86f55c28ac8c0c48d2b5e6f981aee950913f869`) via atomic temp-file replacement.
  - Integrated into `scripts/bootstrap_install.py` (`install.ps1`) and exposed cleanly via `EVAL_FIXTURE_PATH` config so the source-only ZIP excludes all datasets while preserving full 40-question evaluation after installation.
- **Source-Only CEHPOINT Packaging (`scripts/package_cehpoint_source.py`):**
  - Produces lightweight `dist/NIYAM-CEHPOINT-SOURCE.zip` with sidecar SHA-256 and file manifest, excluding installed packages, build outputs, statutory PDFs, evaluation fixtures, reports, docs, model caches, databases, and `.env` secrets.
  - Performs ZIP integrity, single-root, duplicate-path, traversal, prohibited-file, and SHA-256-allowlisted secret scanning across all included text files.
- **Reproducibility & Automated Tests:**
  - Added `backend/constraints.tested-py310.txt` capturing verified Python package versions (`Python 3.10.11`).
  - Added `backend/tests/test_demo_mode.py`, `backend/tests/test_bootstrap_evaluation_data.py`, and `src/test/demo-mode-ui.test.tsx`.
  - Refactored `backend/tests/test_day2_retrieval_benchmark.py` and `backend/tests/test_day3_evaluation_dataset.py` so source-only test suites run cleanly with synthetic `tmp_path` fixtures when production fixtures are absent.

### Changed & Fixed

- **Installer & Lifecycle Hardening (`install.ps1`, `start.ps1`):**
  - Enforced Vite `8.1.7` Node.js semver check (`^20.19.0 || >=22.12.0`), rejecting Node 18, 19, 20.18, 21, and 22.11 before `npm ci`.
  - Verified required bootstrap scripts in Stage A, added port-conflict detection and frontend readiness polling to `start.ps1`, and prevented orphan backend processes if frontend launch fails.
- **Evaluation Error Handling (`evaluator.py`, `api/routes/evaluation.py`, `evaluation.tsx`, `EvaluationRunControls.tsx`):**
  - Returns structured `404 evaluation_dataset_unavailable` / `422 invalid_evaluation_dataset` errors with recovery instructions instead of unhandled 500 tracebacks, and disables run submission in the UI with a clear unavailable banner when the dataset is missing.
- **Honest Claim-Linkage Documentation & Version Alignment:**
  - Clarified `verify_claims_support()` docstring to state it verifies source-reference linkage rather than independent semantic legal entailment.
  - Unified API/schema/packager version to `1.0.1` (fixing stale `version="0.1.0"` in `backend/app/main.py`).
- **Self-Contained Documentation (`README.md`):**
  - Removed broken links to excluded `docs/` files, documented measured disk footprint (~`1.63 GB` installed vs. 6 GB review limit), corrected Node.js requirements, eliminated demo vs. admin setup contradictions, and added a complete reviewer & 5–8 minute demo walkthrough.

## [1.0.0] — 2026-12-22

### Added

- **Authentication, RBAC & Data Isolation (`Part A`):**
  - Real server-side authentication using **Argon2id** (`argon2-cffi`) password hashing, HTTP-only `niyam_session` cookies, in-memory `X-CSRF-Token` verification, `Origin` checks, sliding-window login rate limiting, and session rotation/revocation on password change.
  - First-run administrator initialization (`/setup` -> `POST /api/auth/setup`) disabled once any admin exists; administrator user management (`/admin/users`) for creating/disabling associate accounts; `/login` and account password-change flow.
  - Ownership and role isolation enforced on backend routes for research threads, answers, pins, matter workspaces, private custom uploads (`visibility="private"`), LLM settings, usage logs, and evaluation runs. Legacy pre-auth threads migrate safely under initial administrator ownership (`0005_users_sessions_matters_ownership`).
- **Custom PDF / HTML Upload & Official HTTPS Import (`Part B`):**
  - Secure upload (`POST /api/documents/upload`), status/retry (`/api/documents/{id}/status`, `/retry`), and official government HTTPS URL import (`POST /api/documents/import-url`) with SSRF private-IP DNS blocking and redirect validation.
  - BeautifulSoup/`lxml` HTML sanitization stripping active tags, event handlers, and unsafe URI schemes before writing to controlled UUID paths (`data/uploads/<DOC_ID>/`).
  - Automatic SQLite, FTS5, and ChromaDB synchronization with honest `needs_review` labeling for unnumbered/unstructured documents.
- **Configurable Multi-Provider LLM & Persistent Usage Tracking (`Parts C & D`):**
  - Provider abstraction (`backend/app/services/generation/llm_provider.py`) supporting `gemini`, `openai_compatible`, and `local_openai` via `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, and `LLM_TIMEOUT_SECONDS`, preserving backward-compatible `GEMINI_API_KEY` fallback.
  - Persistent `llm_usage_logs` telemetry (`prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_ms`, `error_category`) reporting `null` rather than fake zeros when a provider omits token metadata, plus `/settings` UI.
- **Full-Answer Evaluation Upgrade & Thread Isolation (`Part E`):**
  - Computes `overall_citation_accuracy`, `meets_cehpoint_80_target` (>= 80%), and unsupported-claim rates on `full_answer` / LLM evaluation runs while rendering `N/A` cleanly in `retrieval_only` mode.
  - Evaluation research calls pass `persist_answer=False` so automated benchmarks never pollute user research threads or answers.
- **Matter Workspaces (`Part F`):**
  - Added `matters` and `matter_members` models (`0005`), API routes (`/api/matters`), Matter UI (`/matters`), matter-filtered Research/Threads selectors, and printable Matter brief view (`/matters/$matterId/print`).
- **Packaging, Lifecycle Scripts & Day 5 Audit Preparation (`Parts G, I, J`):**
  - Default `.venv` Windows installation (`install.ps1`, `install.bat`, `scripts/bootstrap_install.py`), lifecycle wrappers (`start.ps1`, `stop.ps1`, safe `uninstall.ps1`), release archiver (`scripts/package_release.py`), and 20-question manual review generator (`scripts/prepare_day5_audit_worksheet.py`, status strictly `pending`).

### Fixed & Verified in Final Day 5 QA

- **Full-Schedule Prompt Context (`research_pipeline.py`):** `_fused_to_llm_passages()` deduplicates split section fragments and passes complete SQLite `Section.full_text` (up to `6,000` chars) so multi-chunk schedules (such as `DPDP_RULES_2025_SCHTHIRD_SCHEDULE` in `D3-032`) reach the LLM intact without modifying chunk hashes.
- **Evaluation RPM Pacing & Rate-Limit Backoff (`llm_provider.py`, `evaluator.py`, `scripts/run_evaluation.py`):** Added `15s`/`30s` `429` exponential backoff and `--delay-seconds 4.5` default pacing in CLI `full-answer` runs (historical run `eval_20261222T144719Z_a54c3cd9` recorded 40/40 passed, `89.36%` overall citation accuracy).
- **Telemetry Filters & Provider Breakdown (`src/routes/settings.tsx`):** Added Matter filter, Administrator User filter, and Provider/Model Breakdown table to `/settings`.
- **Test Isolation (`test_custom_ingestion.py`):** Isolated `CHROMA_PERSIST_DIR` to `tmp_path` so pytest never modifies `storage/chroma`.

### Baseline Summary (Days 1–4 Preserved)

- **Day 1:** 4 verified Indian statutory PDFs (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`), section parser (`209` provisions), chunker (`237` chunks), SQLite persistence, and thin-slice cited research.
- **Day 2:** FTS5 index manager (`sections_fts`, `chunks_fts`), `sentence-transformers/all-MiniLM-L6-v2` + ChromaDB hybrid retrieval with Reciprocal Rank Fusion (`rrf`), canonical citation formatting/verification, and refusal with closest sections.
- **Day 3:** Hierarchical Statutory Library browser (`/sources`), persistent Threads & Pins (`/threads`), printable Thread research notes (`/threads/$threadId/print`), and validated 40-question evaluation dataset (`day3_legal_evaluation_40.json`).
- **Day 4:** Tracked schema migrations (`0001`..`0008`), non-destructive bootstrapper, and interactive Evaluation dashboard (`/evaluation`) with JSON/CSV exports.
