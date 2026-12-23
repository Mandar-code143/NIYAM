# NIYAM — Day 4 Baseline Audit

**Date:** 2026-12-21  
**Starting Commit (`main`):** `91ccf16`  
**Working Branch:** `feature/day-4-evaluation-install-hardening`  
**Uncommitted Local State Preserved:** `data/manifests/source_manifest.json` (`generated_at` timestamp), `package-lock.json` (npm peer metadata)

---

## 1. Baseline Test & Build Results

- **Day 3 Evaluation Fixture (`python scripts\validate_day3_evaluation_set.py`):** `valid: true`, `total_cases: 40`, `error_count: 0`, instruments covered: `DPDP_ACT_2023`, `DPDP_RULES_2025`, `IT_ACT_2000`, `SPDI_RULES_2011`.
- **Backend Pytest (`python -m pytest -c backend\pytest.ini backend\tests -v`):** **`38 passed, 1 skipped`** (`test_live_gemini_section_43a_research` skipped unless `RUN_LIVE_GEMINI_TESTS=1` is set).
- **Frontend Vitest (`npm test`):** **`10 passed`** across 2 test files (`app-routing.test.tsx`: `6`, `day3-library-threads.test.tsx`: `4`).
- **TypeScript (`npx tsc --noEmit`):** **`0 errors`**.
- **ESLint (`npm run lint`):** **`0 errors`**, `6` pre-existing `react-refresh/only-export-components` warnings in `src/components/ui/*`.
- **Production Build (`npm run build`):** Succeeded cleanly (client, SSR, and Nitro server bundles).

## 2. Live Database & Retrieval State

- **Health (`get_health`):** `status='ok'`, `database_connected=True`, `document_count=4`, `section_count=209`, `chunk_count=237`, `gemini_configured=True`.
- **Retrieval Status (`get_retrieval_status`):** `chroma_available=True`, `collection_name='niyam_legal_chunks_v1'`, `indexed_chunk_count=237`, `expected_chunk_count=237`, `index_in_sync=True`, `index_compatible=True`, `embedding_model='sentence-transformers/all-MiniLM-L6-v2'`, `embedding_dimension=384`, `fts5_available=True`, `fts5_in_sync=True`, `degraded_mode=False`.

## 3. Day 4 Gaps Identified

1. **One-Command Windows Installer & Migration Safety:**
   - No root `install.ps1` / `install.bat` or non-destructive Python bootstrapper exists.
   - `init_database()` calls `Base.metadata.create_all()` only without explicit `schema_migrations` revision tracking or tested upgrade verification on copied Day 3 databases.
2. **Reproducible 40-Question Evaluation Engine & `/evaluation` Dashboard:**
   - No `backend/app/services/evaluation/` modules, `/api/evaluation` routes, or `scripts/run_evaluation.py` CLI exist yet (only `scripts/evaluate_retrieval.py` for the 24-query Day 2 retrieval benchmark).
   - No `/evaluation` route or UI for running evaluations, inspecting per-case evidence/citations/refusals, comparing compatible runs, or exporting JSON/CSV.
3. **`D3-025` Cross-Instrument Retrieval Miss:**
   - In Day 3 diagnostics (`31/32` primary sets in top 8), `D3-025` ranked `DPDP_RULES_2025_R6` at #1 while `DPDP_ACT_2023_S8` fell outside top 8. Requires targeted inspection and smallest measured improvement.
4. **Security Hardening & Documentation:**
   - Need request-size guard / HTTP validation tests across all public endpoints, explicit `docs/SECURITY.md` documenting single-user local boundaries and prompt-injection/PDF/CORS controls, and `docs/DAY4_COMPLETION_REPORT.md`.
