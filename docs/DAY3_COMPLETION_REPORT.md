# NIYAM — Day 3 Completion Report

**Assessment:** CEHPOINT Round 2 — AI Engineering Intern (LLM Agents & Tool Use)  
**Date:** 2026-12-18  
**Branch:** `feature/day-3-library-threads-evaluation`

---

## A. Day 3 Objective

Deliver five verified capabilities on top of the Day 1–2 baseline (`4` official statutory instruments, `209` provisions, `237` chunks):

1. Hierarchical statutory library browser with cross-document search and full provision inspection.
2. Persistent multi-turn research threads stored in SQLite with durable claim-to-citation linkages.
3. Persistent pinning of answers and statutory provisions within threads.
4. Clean printable research notes (`Print / Save as PDF`) preserving citations, refusals, pinned items, and disclaimers.
5. Validated, corpus-checked 40-question legal evaluation dataset separate from the Day 2 benchmark.

---

## B. Library Browser

- **Backend API ([Document & Library routes](../backend/app/api/routes/documents.py), [Schemas](../backend/app/database/schemas.py)):**
  - Exposed `parent_section_id` in `SectionSummary` and increased `GET /api/documents/{document_id}/sections` max limit to `500`.
  - Added parameterized cross-document search `GET /api/library/search` with `q` (1–200 chars), optional `document_id` and `provision_type` filters, bounded pagination, exact identifier ranking (including `"Section 43A"` and `"Rule 8"` syntax), bounded match excerpts, and canonical citations.
- **Frontend UI ([Sources route](../src/routes/sources.tsx), [LibraryBrowser](../src/components/library/LibraryBrowser.tsx)):**
  - Built pure cycle-safe tree builder [buildProvisionTree.ts](../src/components/library/buildProvisionTree.ts) grouping stored provisions by `parent_section_id`, `part_name`, `chapter_name`, and honest document-type fallbacks (`Rules`, `Schedules`, `Other provisions`).
  - Added keyboard-accessible [DocumentTree.tsx](../src/components/library/DocumentTree.tsx) and [TreeNode.tsx](../src/components/library/TreeNode.tsx) (`ArrowUp`/`ArrowDown`/`ArrowLeft`/`ArrowRight`/`Enter`), debounced [LibrarySearch.tsx](../src/components/library/LibrarySearch.tsx) with React Query `AbortSignal`, and [ProvisionDetailPanel.tsx](../src/components/library/ProvisionDetailPanel.tsx) showing hierarchy, PDF page spans, canonical citation copy, **visible parser status/warnings**, official URLs, and **Pin provision**.
- **Tests:** [test_library_browser.py](../backend/tests/test_library_browser.py) (`2 passed`), Vitest tree/panel checks in [day3-library-threads.test.tsx](../src/test/day3-library-threads.test.tsx).

---

## C. Research Threads

- **Database Schema ([Models](../backend/app/database/models.py)):** Added `AnswerClaim` (`uq_answer_claim_order`) and `AnswerClaimCitation` (`uq_claim_citation_section`) tables to persist claim-level links durably alongside `Thread`, `Answer`, and `Citation`.
- **Pipeline & Service ([Research pipeline](../backend/app/services/research_pipeline.py), [Thread service](../backend/app/services/threads/thread_service.py), [Thread routes](../backend/app/api/routes/threads.py)):**
  - Updated `_ensure_thread` to refresh `Thread.updated_at` inside the same transaction whenever any `Answer` is persisted, stored serialized `closest_sections` metadata on refusals, and persisted `AnswerClaim` + `AnswerClaimCitation` rows only for verified answerable responses (never persisting claims on refusals).
  - Implemented `GET /api/threads`, `POST /api/threads`, `GET /api/threads/{thread_id}`, and `PATCH /api/threads/{thread_id}` (retrieval never re-invokes Gemini). Updated CORS in [main.py](../backend/app/main.py) to permit `PATCH` and `DELETE`.
- **Frontend UI ([Threads route](../src/routes/threads.index.tsx), [ThreadWorkspace](../src/components/threads/ThreadWorkspace.tsx), [Research route](../src/routes/index.tsx)):** Added `ThreadList`, `ThreadHeader` (inline rename + Print link), `ThreadMessage`, and active-thread selector on `/` so research queries attach to SQLite threads and persist across reloads.
- **Tests:** [test_threads.py](../backend/tests/test_threads.py) (`2 passed`).

---

## D. Pinning

- **Model & Service ([Models](../backend/app/database/models.py), [Thread service](../backend/app/services/threads/thread_service.py)):** Added `ThreadPin` with SQLite check constraints enforcing exclusive XOR targets (`target_type IN ('answer', 'section')`), `suggestion_only` tracking, and uniqueness constraints preventing duplicate answer or section pins per thread. Rejects cross-thread answer pins and missing targets.
- **Endpoints ([Thread routes](../backend/app/api/routes/threads.py)):** `GET /api/threads/{thread_id}/pins`, `POST /api/threads/{thread_id}/pins` (idempotent repeat handling), and `DELETE /api/threads/{thread_id}/pins/{pin_id}`.
- **Frontend UI ([PinnedItems](../src/components/threads/PinnedItems.tsx), [PinToThreadDialog](../src/components/threads/PinToThreadDialog.tsx)):** Added Pin/Unpin buttons on `ResearchAnswer`, `ClosestProvisions` (pinned with `suggestion_only: true` and explicit unverified warning badge), and `ProvisionDetailPanel` (with thread selection/creation modal on `/` and `/sources`).
- **Tests:** [test_thread_pins.py](../backend/tests/test_thread_pins.py) (`1 passed`).

---

## E. Printable Research Notes

- **Route & Layout ([Print route](../src/routes/threads.$threadId.print.tsx), [Print CSS](../src/styles.css)):** Built dedicated `/threads/$threadId/print` leaf route (using `threads.index.tsx` so print notes render outside `AppShell` sidebar chrome) with `@media print` grayscale-safe rules and `break-inside: avoid` card layout.
- **Included Content:** Document header (NIYAM branding, thread title, timestamp, thread ID, corpus scope), numbered query/answer history with `ANSWERABLE` / `REFUSED` badges, claim-level reference links, consolidated Verified Statutory References list with official URLs and page spans, Pinned Material (with `suggestion_only` tags & user notes), and explicit Responsible-Use & Citation Integrity disclaimers.
- **Browser Check:** Verified in live headless Chromium walkthrough on `http://localhost:3000/threads/<id>/print` (`aside`/`nav` hidden cleanly, zero clipped content, all 3 turns, verified citations, pinned items, and disclaimer rendered).

---

## F. 40-Question Evaluation Dataset

- **Dataset ([day3_legal_evaluation_40.json](../backend/tests/fixtures/day3_legal_evaluation_40.json)):** Separate from the 24-question Day 2 internal benchmark ([day2_retrieval_benchmark.json](../backend/tests/fixtures/day2_retrieval_benchmark.json)).
- **Category Breakdown:** `exact_identifier` (`8`), `conceptual_paraphrase` (`10`), `cross_instrument` (`8`), `definitions_and_schedules` (`6`), `ambiguous_provision` (`4`), `out_of_scope_or_unanswerable` (`4`) = **`40` questions** covering all 4 instruments (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`).
- **Validator & Tests ([validate_day3_evaluation_set.py](../scripts/validate_day3_evaluation_set.py), [day3_evaluation_validation.json](../reports/day3_evaluation_validation.json), [test_day3_evaluation_dataset.py](../backend/tests/test_day3_evaluation_dataset.py)):** Verified against live `storage/niyam.db` (`total_cases: 40`, `error_count: 0`, `valid: true`, all `source_pages` verified against stored sections).
- **40-Question Hybrid Retrieval Diagnostic Preview:** `PRIMARY_ALL_IN_TOP8 = 31/32` (`96.9%`), `REF_ERRS = []` (`8/8` refusals matched expected codes; `0` false refusals). Single miss (`D3-025`) returned `DPDP_RULES_2025_R6` rank #1 while `DPDP_ACT_2023_S8` fell outside top 8 because `"encryption"`, `"access control"`, and `"log retention"` text resides specifically in Rule 6.

---

## G. Day 1–2 Enhancements

- Refreshed claim-level UI wording in [ResearchAnswer.tsx](../src/components/research/ResearchAnswer.tsx) to state that claims are linked to verified statutory source references (clarifying provenance tracking vs. independent legal adjudication).
- Increased frontend research query timeout in [api.ts](../src/lib/api.ts) from `45_000 ms` to `90_000 ms` after observing a cold-start client timeout (`all-MiniLM-L6-v2` first load + live Gemini latency) during live browser walkthrough while the backend persisted the answer cleanly.
- Added `"endOfLine": "auto"` in [.prettierrc](../.prettierrc) so Windows CRLF checkouts do not cause false Prettier lint failures.

---

## H. Validation Results (Post-Final Edit)

- **Day 3 Dataset Validator (`python scripts\validate_day3_evaluation_set.py`):** `valid: true`, `total_cases: 40`, `error_count: 0`.
- **Backend Pytest (`python -m pytest -c backend\pytest.ini backend\tests -v`):** **38 passed, 1 skipped** (`test_live_gemini_section_43a_research` skipped unless `RUN_LIVE_GEMINI_TESTS=1` is set).
- **Frontend Vitest (`npm test`):** **10 passed** across 2 test files (`app-routing.test.tsx`: 6, `day3-library-threads.test.tsx`: 4).
- **TypeScript (`npx tsc --noEmit`):** **0 errors**.
- **ESLint (`npm run lint`):** **0 errors** (6 pre-existing `react-refresh/only-export-components` warnings in `src/components/ui/*`).
- **Production Build (`npm run build`):** **Succeeded** (`.output/public` + `.output/server`).
- **Live Browser E2E Walkthrough (`http://localhost:3000`):** Verified `/sources` global search & tree inspection (`Section 43A`), `/threads` creation + live Gemini S43A query + S999 `no_evidence` refusal + browser reload persistence, cross-page `/sources` → `/threads` pinning & unpinning, and `/threads/<id>/print` clean print rendering.

---

## I. Known Limitations

- The 40-question dataset currently validates corpus integrity and retrieval diagnostic preview; automated full-corpus LLM evaluation dashboards and aggregate metrics belong to Day 4.
- `Thread` APIs assume a local single-user workstation without authentication or multi-user tenant isolation.
- Stored `LegalStatus` entries remain unpopulated pending official Gazette commencement integration in a later milestone.
- Pre-existing `src/components/ui/*` files emit 6 `react-refresh/only-export-components` lint warnings (preserved untouched).

---

## J. Day 4 Plan

1. Build the Day 4 evaluation runner & dashboard executing the 40-question evaluation dataset with reproducible retrieval + answer/citation metrics.
2. Harden clean-machine setup, startup health diagnostics, error/input validation, and operational documentation.
3. Evaluate Day 3 diagnostic miss (`D3-025`) with data-backed multi-provision retrieval tuning while preserving exact identifier precision.
