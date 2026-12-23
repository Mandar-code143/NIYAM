# Changelog

All notable changes to **NIYAM — Cited Statutory Legal Research Assistant** are documented in this file.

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
  - Default `.venv` Windows installation (`install.ps1`, `install.bat`, `scripts/bootstrap_install.py`), lifecycle wrappers (`start.ps1`, `stop.ps1`, safe `uninstall.ps1`), release archiver (`scripts/package_release.py` -> `dist/niyam-v1.0.0.zip` + `.sha256` + manifest), and 20-question manual review generator (`scripts/prepare_day5_audit_worksheet.py` -> `docs/DAY5_MANUAL_AUDIT_WORKSHEET.md`, status strictly `pending`).

### Fixed & Verified in Final Day 5 QA

- **Full-Schedule Prompt Context (`research_pipeline.py`):** `_fused_to_llm_passages()` deduplicates split section fragments and passes complete SQLite `Section.full_text` (up to `6,000` chars) so multi-chunk schedules (such as `DPDP_RULES_2025_SCHTHIRD_SCHEDULE` in `D3-032`) reach the LLM intact without modifying chunk hashes.
- **Evaluation RPM Pacing & Rate-Limit Backoff (`llm_provider.py`, `evaluator.py`, `scripts/run_evaluation.py`):** Added `15s`/`30s` `429` exponential backoff and `--delay-seconds 4.5` default pacing in CLI `full-answer` runs, completing live 40-question evaluation (`eval_20261222T144719Z_a54c3cd9`) at **40/40 passed (`0` errors, `89.36%` overall citation accuracy)**.
- **Telemetry Filters & Provider Breakdown (`src/routes/settings.tsx`):** Added Matter filter, Administrator User filter, and Provider/Model Breakdown table to `/settings`.
- **Test Isolation (`test_custom_ingestion.py`):** Isolated `CHROMA_PERSIST_DIR` to `tmp_path` so pytest never modifies `storage/chroma`.

### Baseline Summary (Days 1–4 Preserved)

- **Day 1:** 4 verified Indian statutory PDFs (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`), section parser (`209` provisions), chunker (`237` chunks), SQLite persistence, and thin-slice cited research.
- **Day 2:** FTS5 index manager (`sections_fts`, `chunks_fts`), `sentence-transformers/all-MiniLM-L6-v2` + ChromaDB hybrid retrieval with Reciprocal Rank Fusion (`rrf`), canonical citation formatting/verification, and refusal with closest sections.
- **Day 3:** Hierarchical Statutory Library browser (`/sources`), persistent Threads & Pins (`/threads`), printable Thread research notes (`/threads/$threadId/print`), and validated 40-question evaluation dataset (`day3_legal_evaluation_40.json`).
- **Day 4:** Tracked schema migrations (`0001`..`0008`), non-destructive bootstrapper, and interactive Evaluation dashboard (`/evaluation`) with JSON/CSV exports.
