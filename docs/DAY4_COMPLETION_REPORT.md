# NIYAM — Day 4 Completion Report

**Assessment:** CEHPOINT Round 2 — AI Engineering Intern (LLM Agents & Tool Use)  
**Product:** NIYAM — Cited Legal Research Assistant for Indian IT and Data Protection Law  
**Date:** 2026-12-21  
**Branch:** `feature/day-4-evaluation-install-hardening` (from `main` @ `91ccf16`)

---

## 1. Executive Summary

Day 4 delivers reproducible installation and schema migration safety, a persistent 40-question evaluation engine and `/evaluation` dashboard, a measured cross-instrument retrieval improvement resolving the inherited `D3-025` miss, and explicit local workstation security hardening:

1. **One-Command Windows Installer & Tracked SQLite Migrations:** Idempotent Windows setup (`install.ps1` / `install.bat` -> `scripts/bootstrap_install.py`) and tracked schema revisions (`0001_day1_core_tables` .. `0004_day4_evaluation_runs`) that preserve existing `.env` keys, Day 3 user threads/pins, SQLite databases, and Chroma indexes.
2. **Reproducible 40-Question Evaluation Engine & `/evaluation` UI:** Supports `retrieval_only` (default), `full_answer` (opt-in Gemini), and `selected_cases`, tracks dataset/corpus/commit hashes, separates execution errors (`partial` status) from legal/retrieval failures, persists immutable JSON artifacts under `reports/evaluations/` plus SQLite `evaluation_runs`, exports JSON/CSV, and compares compatible runs.
3. **`D3-025` Cross-Instrument Improvement:** Added conditional `document_hint` alignment (`RRF_DOC_HINT_WEIGHT=0.35`) when multi-instrument queries mention specific statutes without `document_id` lock-in, improving the 40-question `retrieval_only` pass rate from **`39/40`** (`R@5=0.9219, R@8=0.9844`) to **`40/40`** (`R@5=0.9531, R@8=1.0`) with zero regressions on the 24-query Day 2 benchmark.
4. **Security Hardening & Documentation:** Enforced loopback-only CORS by default (`ENABLE_LAN_CORS=false`), bounded HTTP payload sizes (`MAX_REQUEST_BODY_BYTES=262144`, returning `413 request_too_large`), log secret redaction (`_SecretRedactionFilter`), and documented explicit single-user trust boundaries in [SECURITY.md](SECURITY.md).

---

## 2. One-Command Windows Installation & Database Migrations

- **Windows Entry Points:** [install.ps1](../install.ps1), [install.bat](../install.bat), [bootstrap_install.py](../scripts/bootstrap_install.py)
  - Validates PowerShell / Python (>=3.10) / Node.js / npm prerequisites and available disk space cleanly.
  - Preserves existing `.env` secrets unconditionally; copies `.env.example` only when missing.
  - Verifies the four official PDFs (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`), reporting missing/corrupt sources honestly without silently pulling untrusted mirrors.
  - Applies tracked SQLite migrations idempotently (`0004_day4_evaluation_runs`, `table_count=26`, `PRAGMA foreign_key_check`), bootstraps missing/changed corpus records, syncs SQLite FTS5 (`sections_fts`, `chunks_fts`), and synchronizes ChromaDB (`storage/chroma/`).
  - Supports read-only inspection via `powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -CheckOnly`, verified on the workspace:
    - `Environment (.env): preserved (gemini_configured=True)`
    - `Official PDFs: 4/4 valid`
    - `DB Schema Revision: 0004_day4_evaluation_runs (newly applied: 0)`
    - `Corpus Records: 4 docs, 209 provisions, 237 chunks`
    - `FTS5 Synchronized: True`
    - `Vector Index Status: synced (237 indexed chunks)`
- **Tracked Schema Upgrade Utility:** [migrations.py](../backend/app/database/migrations.py), [upgrade_db.py](../scripts/upgrade_db.py), integrated into [database.py](../backend/app/database/database.py) (`init_database()`).
- **Tests ([test_installer_and_migrations.py](../backend/tests/test_installer_and_migrations.py)):** `3 passed` — verifies copied Day 3 DB preservation (`threads`, `answers`, `citations`, `claims`, `pins`), idempotent re-runs, `.env` preservation, missing/corrupt PDF failure reporting, missing Gemini warning, and simulated Chroma degraded mode.

---

## 3. Reproducible 40-Question Evaluation Engine

- **Backend Modules:**
  - [metric_calculator.py](../backend/app/services/evaluation/metric_calculator.py) — per-case & aggregate metrics using all expected primary section IDs as the denominator for `primary_recall_at_5` / `primary_recall_at_8`, `MRR`, `nDCG@5`, exact identifier success rate, refusal accuracy (`correct_refusal_rate`, `false_refusal_rate`, `false_answer_rate`), citation existence/relevance/recall, and strict exclusion of `error_cases` from legal pass rates.
  - [evaluation_store.py](../backend/app/services/evaluation/evaluation_store.py) — immutable JSON persistence under `reports/evaluations/`, SQLite indexing (`EvaluationRun` in [models.py](../backend/app/database/models.py)), filename-safe path validation (`400 invalid_run_id`), CSV export, and `compare_evaluation_runs()` compatibility checks (`dataset_id`, `dataset_version`, `dataset_sha256`, `corpus_hash`, `mode`, metric schema).
  - [evaluator.py](../backend/app/services/evaluation/evaluator.py) & [evaluation_runner.py](../backend/app/services/evaluation/evaluation_runner.py) — executes `retrieval_only`, `full_answer`, or validated `selected_cases`, preventing overlapping runs (`EvaluationCoordinator`).
  - [evaluation.py](../backend/app/api/routes/evaluation.py) & [run_evaluation.py](../scripts/run_evaluation.py) — FastAPI routes (`GET /api/evaluation/dataset`, `GET /api/evaluation/runs`, `POST /api/evaluation/run`, `GET /api/evaluation/runs/{run_id}`, `GET /api/evaluation/runs/{run_id}/export`, `GET /api/evaluation/compare`) and CLI entrypoint.
- **Tests:** [test_evaluation_metrics.py](../backend/tests/test_evaluation_metrics.py), [test_evaluation_runner.py](../backend/tests/test_evaluation_runner.py), [test_evaluation_api.py](../backend/tests/test_evaluation_api.py) — `5 passed`.

---

## 4. Measured Retrieval Improvement (`D3-025`) & Reproducible Runs

- **Root Cause Analysis ([DAY4_BASELINE_AUDIT.md](DAY4_BASELINE_AUDIT.md)):**
  - In baseline run `eval_20261221T141120Z_de04232b` (`39/40` passed), cross-instrument query `D3-025` (_"What minimum security safeguards such as encryption, access control, and log retention are required under the DPDP Act, 2023 and DPDP Rules, 2025?"_) detected hints `['DPDP_ACT_2023', 'DPDP_RULES_2025']`, ranked `DPDP_RULES_2025_R6` #1, and ranked `DPDP_ACT_2023_S8` at lexical #4 — but fused RRF placed `DPDP_ACT_2023_S8` at rank #9 (`0.01562`), pushed below single-channel `IT_ACT_2000` hits.
- **Implemented Fix:** Added a configurable `document_hint` alignment channel (`rrf_doc_hint_weight: float = 0.35` in [config.py](../backend/app/config.py) and `.env.example`, applied in [hybrid_retriever.py](../backend/app/services/retrieval/hybrid_retriever.py) only when `document_id is None` and `doc_hints` is non-empty).

| Run / Benchmark                                  | Mode                                               | Result                                                                 | R@5                      | R@8                   | MRR                      | nDCG@5                   | Correct Refusal |
| :----------------------------------------------- | :------------------------------------------------- | :--------------------------------------------------------------------- | :----------------------- | :-------------------- | :----------------------- | :----------------------- | :-------------- |
| Baseline `eval_20261221T141120Z_de04232b`        | `retrieval_only` (40 cases)                        | `39 passed, 1 failed` (`D3-025`)                                       | `0.9219`                 | `0.9844`              | `0.8542`                 | `0.8476`                 | `1.0`           |
| Tuned `eval_20261221T141527Z_704a4884`           | `retrieval_only` (40 cases)                        | **`40 passed, 0 failed`**                                              | **`0.9531`** (`+0.0312`) | **`1.0`** (`+0.0156`) | **`0.8604`** (`+0.0062`) | **`0.8626`** (`+0.0150`) | **`1.0`**       |
| Live Smoke `eval_20261221T141939Z_45b40e1e`      | `selected_cases` (`D3-001,D3-025,D3-040` + Gemini) | **`3 passed, 0 failed`** (`existence=1.0, rel_prec=1.0, prim_rec=1.0`) | `0.75`                   | `1.0`                 | `1.0`                    | `0.8065`                 | `1.0`           |
| Offline Sandbox `eval_20261221T141804Z_ac123fb0` | `selected_cases` (network blocked)                 | `partial` (`1 passed, 2 generation_error`)                             | —                        | —                     | —                        | —                        | `1.0`           |

- **Day 2 Regression Check (`python scripts\evaluate_retrieval.py --k 5`):** `hybrid_rrf` recorded `precision_at_5=0.31`, `recall_at_5=0.9`, `mrr=0.8792`, `ndcg_at_5=0.7652`, `exact_identifier_rate=1.0`, `refusal_precision=1.0`, `false_answer_rate=0.0`, `failures=[]`.

---

## 5. Evaluation Dashboard UI (`/evaluation`)

- Implemented [evaluation.tsx](../src/routes/evaluation.tsx), wired in [Sidebar.tsx](../src/components/layout/Sidebar.tsx) and [api.ts](../src/lib/api.ts), with modular components:
  - [EvaluationRunControls.tsx](../src/components/evaluation/EvaluationRunControls.tsx) — mode switcher (`retrieval_only`, `selected_cases`, `full_answer`), comma-separated case ID validation, and history refresh.
  - [EvaluationKpiGrid.tsx](../src/components/evaluation/EvaluationKpiGrid.tsx) — persisted run metadata, honest status badges (`completed` / `partial` / `failed`), KPI cards, and real JSON/CSV export links.
  - [EvaluationCaseTable.tsx](../src/components/evaluation/EvaluationCaseTable.tsx) & [EvaluationCaseInspector.tsx](../src/components/evaluation/EvaluationCaseInspector.tsx) — outcome & category filtering, RRF fused ranks, channel ranks, missed primaries, refusal reasons, and error diagnostics.
  - [EvaluationComparePanel.tsx](../src/components/evaluation/EvaluationComparePanel.tsx) — baseline vs. candidate selector displaying compatibility status and numeric deltas.
- **Vitest Coverage ([day4-evaluation.test.tsx](../src/test/day4-evaluation.test.tsx), [app-routing.test.tsx](../src/test/app-routing.test.tsx)):** `14 passed` across `3` frontend test files.

---

## 6. Security Hardening & Validation

- Documented full threat model, trust boundaries, and explicit single-user local limitation (no fake client login gate) in [SECURITY.md](SECURITY.md).
- Added loopback-only CORS default (`ENABLE_LAN_CORS=false`), HTTP `413 request_too_large` payload size middleware (`MAX_REQUEST_BODY_BYTES=262144`), and log secret redaction (`_SecretRedactionFilter`, `redact_secret_text`) in [main.py](../backend/app/main.py) and [config.py](../backend/app/config.py).
- Verified in [test_security_and_validation.py](../backend/tests/test_security_and_validation.py) (`5 passed`): secret redaction, loopback vs. LAN CORS opt-in, `413` body guard, `422`/`400` malformed & traversal input validation, official PDF host allow-list & magic-byte validation, prompt-injection segregation markers, refusal scope screening, and citation verification rejection rules.

---

## 7. Final Post-Edit Verification Results

- **Day 3 Fixture Validation (`python scripts\validate_day3_evaluation_set.py`):** `valid: true`, `total_cases: 40`, `error_count: 0`.
- **Database Migration Status (`python scripts\upgrade_db.py --check`):** `up_to_date: true`, `current_revision: 0004_day4_evaluation_runs`, `table_count: 26`.
- **Installer Check (`install.ps1 -CheckOnly`):** `COMPLETED`, `4/4` valid PDFs, `4 docs, 209 provisions, 237 chunks`, `FTS5 Synchronized: True`, `Vector Index Status: synced (237 indexed chunks)`.
- **Backend Pytest (`python -m pytest -c backend\pytest.ini backend\tests -v`):** **`51 passed, 1 skipped`** (`test_live_gemini_section_43a_research` skipped unless `RUN_LIVE_GEMINI_TESTS=1`).
- **Frontend Checks:** `npm test` **`14 passed`** (`3` files); `npx tsc --noEmit` **`0 errors`**; `npm run lint` **`0 errors`** (`6` pre-existing `react-refresh` warnings in `src/components/ui/*`); `npm run build` clean client + SSR + Nitro bundle build.
- **Live FastAPI HTTP Probe (`uvicorn` on `127.0.0.1:8012`):** `HEALTH=ok DOCS=4 SEC=209 CHUNK=237 DEGRADED=False FTS5_SYNC=True VEC=237`, `DATASET=40`, `RUNS=4`, `COMPARE_OK=True`, `DELTA_R5=0.0312`, `DELTA_R8=0.0156`, `CSV_CHARS=6747`.
