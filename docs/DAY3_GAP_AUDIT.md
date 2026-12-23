# NIYAM — Day 3 Baseline & Gap Audit

**Date:** 2026-12-18  
**Branch:** `feature/day-3-library-threads-evaluation` (from `main` @ `647324e`)

## 1. Baseline Verification (Phase 0)

- **Backend Pytest (`python -m pytest -c backend\pytest.ini backend\tests -v`):** `32 passed, 1 skipped` (`test_live_gemini_section_43a_research` skipped without `RUN_LIVE_GEMINI_TESTS=1`).
- **Frontend Vitest (`npm test`):** `6 passed` (`src/test/app-routing.test.tsx`).
- **TypeScript (`npx tsc --noEmit`):** `0 errors`.
- **Production Build (`npm run build`):** Succeeded cleanly.
- **ESLint Baseline (`npm run lint`):** Failed with `1489` `prettier/prettier` CRLF (`Delete ␍`) errors caused by Windows git checkout line endings against `.prettierrc` default LF, plus 6 pre-existing `react-refresh` warnings in `src/components/ui/*`. Fixed by adding `"endOfLine": "auto"` to `.prettierrc`.
- **Live SQLite & ChromaDB Corpus Check:**
  - `IT_ACT_2000`: 126 provisions (122 `section`, 4 `schedule`; 12 distinct chapters + unchaptered schedules/front-sections).
  - `DPDP_ACT_2023`: 45 provisions (44 `section`, 1 `schedule`; 9 distinct chapters + schedule).
  - `SPDI_RULES_2011`: 8 provisions (`rule`; no chapters).
  - `DPDP_RULES_2025`: 30 provisions (23 `rule`, 7 `schedule`; no chapters).
  - `parent_section_id` currently populated: `0` rows (schema supports it, tree builder must support both `parent_section_id` and chapter/type grouping safely).
  - ChromaDB (`niyam_legal_chunks_v1`): `237 / 237` chunks indexed, `index_in_sync=True`, `fts5_in_sync=True`, `degraded_mode=False`, `gemini_configured=True`.

## 2. Day 3 Gaps Identified

1. **Statutory Library Browser (`/sources` + API):**
   - `SectionSummary` does not expose `parent_section_id`.
   - No cross-document search endpoint (`GET /api/library/search`).
   - `/sources` renders only a flat paginated list (`DocumentDetail` + `ProvisionList`), lacking a hierarchical tree browser (`part_name`, `chapter_name`, `provision_type`, `parent_section_id`), all-document search, citation copy, or Pin action.
2. **Persistent Research Threads:**
   - `Thread`, `Answer`, `Citation` tables exist and `run_research_query` accepts `thread_id`, but `Thread.updated_at` is not explicitly bumped when adding answers, claim-level citations (`AnswerClaim`, `AnswerClaimCitation`) are not persisted durably, and there is no `threads.py` API (`GET/POST /api/threads`, `GET/PATCH /api/threads/{id}`).
   - Frontend Research page calls `askResearchQuestion` without a `threadId` and has no `/threads` route or thread sidebar/history UI.
   - `backend/app/main.py` CORS `allow_methods` only allows `GET, POST, OPTIONS` (needs `PATCH`, `DELETE`).
3. **Persistent Pinning:**
   - No `ThreadPin` SQLAlchemy model or `/api/threads/{thread_id}/pins` endpoints (`GET`, `POST`, `DELETE`) for pinning answers or statutory sections.
   - No Pin/Unpin controls in research answers, evidence/citation drawers, or library detail view.
4. **Printable Research Notes:**
   - No `/threads/$threadId/print` route or `@media print` stylesheets hiding chrome/controls while rendering full research conversation, canonical citations, pinned provisions, and responsible-use disclaimers.
5. **Day 3 40-Question Evaluation Dataset:**
   - Only `backend/tests/fixtures/day2_retrieval_benchmark.json` (24 cases) exists; need `backend/tests/fixtures/day3_legal_evaluation_40.json` with 40 verified cases across all 4 instruments and 6 categories, plus `scripts/validate_day3_evaluation_set.py` and `backend/tests/test_day3_evaluation_dataset.py`.
