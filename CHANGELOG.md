# Changelog

All notable changes to **NIYAM — Cited Statutory Legal Research Assistant** are documented in this file.

## [1.0.4] — 2026-12-25

### Post-Release Hardening (2026-12-26)

- **Isolated Tests from `.env` Demo Mode (`backend/tests/conftest.py`):** Added an `autouse=True` fixture setting `NIYAM_DEMO_MODE=false` during test runs so reviewer `.env` files with `NIYAM_DEMO_MODE=true` never cause `403 setup_disabled_in_demo_mode` failures in setup/auth tests.
- **Non-Fatal Partial Bootstrap & `certifi` TLS Fallback (`scripts/bootstrap_install.py`, `backend/app/services/ingestion/download_service.py`):** Added a TLS-verified `certifi` retry when `egazette.gov.in` / `.gov.in` fails certificate verification on Linux, and changed bootstrap so a single missing/failed PDF marks `status="degraded"` while continuing to ingest all other valid PDFs instead of leaving `0` provisions.
- **Pytest Working Directory Support (`backend/pytest.ini`, `README.md`):** Updated `pythonpath = . ..` so `pytest` runs cleanly both from the repository root and from inside `backend/`.
- **Linux One-Command Installer & CPU-Only Docker (`install.sh`, `start.sh`, `Dockerfile`, `.dockerignore`):** Added non-destructive CPU-only Linux/macOS setup and startup scripts plus a multi-stage CPU-only Dockerfile; documented both in `README.md` and included them in `scripts/package_cehpoint_source.py`.

### Changed & Fixed

- **Corrected Official Intermediary Rules Corpus (7 → 8 Searchable Instruments):**
  - Replaced `IT_INTERMEDIARY_RULES_2021` with the official March 2026 MeitY consolidated PDF (`[updated as on 10.02.2026]` incorporating corrigenda dated `26.02.2026`, `https://www.meity.gov.in/static/uploads/2026/03/0b576f2071694b52e4cd6bb1b6dfab1e.pdf`, `33` pages, `437,556` B, SHA-256 `a4c1a468dab5ffa29280a8d37a10a2a0d4d2644394ce5254db5b9eb714422c9d`), containing the corrected *Bharatiya Nyaya Sanhita, 2023 (45 of 2023) read with the Bharatiya Nagarik Suraksha Sanhita, 2023 (46 of 2023)* wording.
  - Promoted `IT_INTERMEDIARY_CORRIGENDUM_2026` (**`G.S.R. 148(E)`**, Gazette Issue No. 142 dated 26 Feb 2026, `https://www.meity.gov.in/static/uploads/2026/03/20c30107195f68865104dd4e16176f4d.pdf`, `2` pages, `612,711` B, SHA-256 `f487995c6657534763a59f0795af9ec0b6e69a997110067cb2096dbd171dfdf0`) into `SOURCES` and parsed English page 2 cleanly as a `needs_review` searchable notification (original `G.S.R. 120(E)` remains separately preserved).
  - Removed `IT_INTERMEDIARY_CORRIGENDUM_GSR_148E_2026` from `SUPPORTING_SOURCES`; kept `G.S.R. 892(E)` and post-June 2025 IT Act updates honestly marked `metadata_only_unverified`.
- **Fixed DPDP Act Aggregate Phased Commencement Transitions (`backend/app/services/ingestion/dpdp_legal_status.py`):**
  - Replaced static `_PARTIAL_SECTIONS` with chronological `_MULTI_PHASE_SECTIONS` under `G.S.R. 843(E)`: Sections `6` and `27` transition `not_yet_in_force` → `partially_in_force` (`2026-11-13`) → `in_force` (`2027-05-13`); Section `44` transitions `not_yet_in_force` → `partially_in_force` (`2025-11-13`) → `in_force` (`2027-05-13`). Section `1` remains `partially_in_force` (only `1(2)` is notified in `G.S.R. 843(E)` — never auto-promoted).
  - Verified idempotent in-place DB transitions across all 7 deterministic boundary dates (`2025-11-12`..`2027-06-01`).
- **Removed Stale Hardcoded Source Counts & Aligned Version (`1.0.4`):**
  - Replaced `"all 4 statutes"` / `"All 4 instruments"` in `src/components/library/LibrarySearch.tsx`, `"the four official PDFs"` in `install.ps1`, and outdated count wording in `README.md`.
  - Updated `APP_VERSION` to **`1.0.4`** across `config.py`, `schemas.py`, `AuthContext.tsx`, `package_cehpoint_source.py`, `README.md`, and `CHANGELOG.md`.
- **Tests & Evaluation:**
  - Updated `test_new_legal_sources.py`, `test_installer_and_migrations.py`, `test_release_audit_regressions.py`, and `test_research_and_api.py` for the 8-instrument corpus, `G.S.R. 148(E)` SHA-256/English-only parsing, consolidated BNS/BNSS wording, and DPDP date-boundary transitions.
  - Re-ran 40-question `retrieval_only` evaluation on the 8-instrument corpus (`eval_20261224T200314Z_c641a334`, `corpus_hash=f12758c91980`): `40/40` passed, `R@5=0.9531`, `R@8=1.0`, `MRR=0.876`, `nDCG@5=0.8659`, `exact_id=1.0`, `correct_refusal=1.0`. (`full_answer` not re-run: no `GEMINI_API_KEY` in `.env`.)

## [1.0.3] — 2026-12-24

### Added

- **Expanded Official Legal Corpus (4 → 7 Searchable Instruments):**
  - Downloaded, SHA-256-verified, parsed, and promoted into `SOURCES`:
    1. `IT_INTERMEDIARY_RULES_2021` — Official MeitY consolidated *IT (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021* `[updated as on 10.02.2026]` (33 pages, **23 rules parsed** cleanly: Rules 1–19, 3A, 4A, 4B, 4C; SHA-256 `7881536e07458e616f6c91b841814cc95b7084edc7ded8a0897a4beaec701351`).
    2. `IT_INTERMEDIARY_AMENDMENT_2026` — Official MeitY Gazette Notification **G.S.R. 120(E)** (10 Feb 2026, SGI amendment; English pp. 8–12 including Clauses 1–5, commencement 20 Feb 2026, `'synthetically generated information'` definition, and Bharatiya Nyaya Sanhita reference, stored as honest `needs_review` searchable full-text notification; SHA-256 `68505940414618f09a9ca078a1af2f33aaa17b6303070ebb5fbbf06a506a18e3`).
    3. `DPDP_COMMENCEMENT_2025` — Official e-Gazette Notification **G.S.R. 843(E)** (Gazette No. 757, 13 Nov 2025, digitally signed 14 Nov 2025; English p. 2 stored as honest `needs_review` searchable full-text notification; SHA-256 `6df25cd8c76ac8eb18cae81835d51d51128ffbf2ed13262843395efddf0998e5`).
  - Remaining corrigenda (`G.S.R. 892(E)`, `G.S.R. 148(E)`) and post-June 2025 IT Act updates remain honestly listed in `SUPPORTING_SOURCES` as `metadata_only_unverified` because direct PDF URLs were not exposed on static HTML.
- **Populated DPDP Phased Commencement `LegalStatus` Rows (`backend/app/services/ingestion/dpdp_legal_status.py`):**
  - Idempotently populates SQLite `legal_status` rows for indexed `DPDP_ACT_2023` sections strictly from `G.S.R. 843(E)`: Phase 1 (`2025-11-13` `in_force`), partial sections (`S.1`, `S.6`, `S.27`, `S.44` as `partially_in_force`), and Phase 3 (`2027-05-13` `not_yet_in_force`). Integrated into `scripts/bootstrap_install.py`.
- **New Tests (`backend/tests/test_new_legal_sources.py`):**
  - Verifies the 7-document source registry, DPDP phased commencement date transitions and idempotent DB sync, all 23 Intermediary Rules (including hyphenated headings and Rule 3 pp. 5–12), and `needs_review` Gazette notifications.

### Fixed

- **Rules Parser Accuracy (`backend/app/services/ingestion/section_parser.py`):**
  - Made `_RULE_KEYWORD_START_RE` case-sensitive so lowercase wrapped cross-references like `"rule 18:"` inside Rule 5 no longer skip Rules 6–17.
  - Added support for `3. (1) Heading:` inline sub-rule markers, preserved hyphenated headings (`Non-observance`, `Self-Regulating`, `Inter-Departmental`), and added a dedicated bilingual Gazette handler for `notification` / `amendment_rules` PDFs that keeps English lines even when the English text begins mid-way on a Hindi-majority page (G.S.R. 120(E) p. 8) and emits an honest `needs_review` full-text searchable unit.
- **Updated Tests & Version Alignment:**
  - Updated `test_installer_and_migrations.py` and `test_research_and_api.py` for all 7 registered sources; aligned version to **`1.0.3`** across config, schemas, UI fallback, packager, README, and CHANGELOG.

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
