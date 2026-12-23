# NIYAM — Day 1 Completion Report

**Date:** 2026-12-16
**Project Root:** `build-it-better-main`

## 1. Original Project Architecture

- **Frontend:** Lovable-connected TanStack Start + React 19 + TypeScript + Vite + Tailwind CSS v4 + Radix UI / shadcn primitives (`src/routes/__root.tsx`, `src/routes/index.tsx` blank placeholder).
- **Backend:** Partial Python FastAPI scaffold (`backend/app/config.py`, `backend/app/database/{database.py,models.py,schemas.py}`, `backend/app/services/ingestion/{source_registry.py,download_service.py}`), no API entrypoint, extractor, parser, chunker, retriever, verifier, or tests.
- **Corpus:** Two existing PDFs (`data/raw/DPDP_ACT_2023.pdf`, `data/raw/DPDP_RULES_2025.pdf`).

## 2. Existing Files Preserved

- `vite.config.ts`, `vitest.config.ts`, `tsconfig.json`, `eslint.config.js`, `package.json`, `components.json`, `AGENTS.md`
- `src/router.tsx`, `src/start.ts`, `src/server.ts`, `src/lib/{error-capture.ts,error-page.ts,lovable-error-reporting.ts,utils.ts}`, `src/components/ui/*`
- `data/raw/DPDP_ACT_2023.pdf`, `data/raw/DPDP_RULES_2025.pdf`
- All 8 SQLAlchemy models in `backend/app/database/models.py` (`Document`, `Section`, `Chunk`, `Thread`, `Answer`, `Citation`, `PageExtraction`, `LegalStatus`)

## 3. Files Modified

- `backend/requirements.txt` (added `truststore>=0.10,<1` for official Windows/gov SSL verification)
- `backend/app/config.py` (anchored default SQLite URL to `PROJECT_ROOT`, added `:3000` and `:5173` CORS defaults)
- `backend/app/database/database.py` (resolved SQLite parent directory cleanly using `PROJECT_ROOT`)
- `backend/app/database/models.py` (added `page_count` and `warnings_json` on `Document`, preserving all 8 models and constraints)
- `backend/app/database/schemas.py` (added `SectionListResponse`, `IngestionRunRequest`, `IngestionRunResponse`)
- `backend/app/services/ingestion/source_registry.py` (verified official `indiacode.gov.in` bitstream URLs for `IT_ACT_2000` & `SPDI_RULES_2011`, publication dates, `SUPPORTING_SOURCES` metadata placeholders)
- `backend/app/services/ingestion/download_service.py` (per-hop `_OfficialRedirectHandler`, `truststore`/`certifi` TLS verification, atomic replacement without deleting existing files prematurely, `verify_source`/`verify_all`, `update_manifest_stages`)
- `src/styles.css` (NIYAM editorial palette converted to OKLCH tokens + serif/sans/mono font tokens + reduced-motion support)
- `src/routes/__root.tsx` (NIYAM metadata and Google Fonts links for `Newsreader`, `Inter`, `IBM Plex Mono`)
- `src/routes/index.tsx` (replaced Lovable blank placeholder with NIYAM Research workspace)
- `src/routeTree.gen.ts` (auto-updated by TanStack Router plugin for `/`, `/sources`, `/ingestion`)
- `src/test/app-routing.test.tsx` (expanded to test `/`, `/sources`, `/ingestion` routes + UI component rendering)
- `README.md`, `.gitignore`, `data/manifests/source_manifest.json`

## 4. Files Added

- `backend/pytest.ini`, `backend/app/__init__.py`, package `__init__.py` files
- `backend/app/main.py`
- `backend/app/api/routes/{health.py,documents.py,research.py,ingestion.py}`
- `backend/app/services/ingestion/{pdf_extractor.py,section_parser.py,chunker.py,ingestion_service.py}`
- `backend/app/services/retrieval/basic_retriever.py`
- `backend/app/services/generation/gemini_service.py`
- `backend/app/services/{citation_verifier.py,research_pipeline.py}`
- `backend/tests/{conftest.py,__init__.py,test_pdf_extractor.py,test_section_parser.py,test_chunker.py,test_database_and_ingestion.py,test_retriever_and_verifier.py,test_research_and_api.py,test_gemini_integration_optional.py}`
- `scripts/{download_sources.py,verify_sources.py}`
- `src/lib/api.ts`
- `src/components/layout/{AppShell.tsx,Sidebar.tsx,Topbar.tsx}`
- `src/components/research/{ResearchComposer.tsx,ResearchAnswer.tsx,ResearchLoading.tsx,ResearchError.tsx}`
- `src/components/evidence/{EvidencePanel.tsx,EvidenceItem.tsx,CitationBadge.tsx,CitationDrawer.tsx,SourceExcerpt.tsx}`
- `src/components/documents/{SourceDocumentList.tsx,SourceDocumentRow.tsx,SourceStatus.tsx,DocumentDetail.tsx,ProvisionList.tsx}`
- `src/components/ingestion/{IngestionPanel.tsx,IngestionSteps.tsx,IngestionWarnings.tsx}`
- `src/routes/{sources.tsx,ingestion.tsx}`
- `.env.example`, `docs/DAY1_GAP_AUDIT.md`, `docs/DAY1_COMPLETION_REPORT.md`

## 5. Database Changes

- Preserved all 8 tables in `storage/niyam.db` (anchored to `PROJECT_ROOT / "storage" / "niyam.db"`).
- Added `page_count` and `warnings_json` columns to `documents` so `DocumentResponse` returns real counts and warnings directly.
- Enforced `PRAGMA foreign_keys=ON` and upsert-safe section persistence respecting `Citation.section_id` `ondelete="RESTRICT"`.

## 6. PDF Extraction Implementation

- `backend/app/services/ingestion/pdf_extractor.py` uses `pymupdf` page-by-page without OCR dependencies.
- Retains verbatim `original_text`, generates whitespace/hyphen-normalized `normalized_text` for search, computes per-page SHA-256 `content_hash`, captures layout `ExtractedBlock` coordinates, and flags rotated, empty, image-only, or degraded pages with explicit warnings.

## 7. Parser Functionality

- `backend/app/services/ingestion/section_parser.py` implements `PARSER_PROFILES` for `IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, and `DPDP_RULES_2025` (plus generic fallback profiles):
  - Skips front-matter/TOC pages in `IT_ACT_2000` (pp. 1–6).
  - Aligns side-column marginal headings (`x0 < 110` or `x0 > 480`) in `DPDP_ACT_2023` by Y-coordinate.
  - Skips Hindi Gazette pages (pp. 1–23) in `DPDP_RULES_2025` and parses English Rules 1–23 + 7 Schedules (pp. 24–41).
  - Isolates `Schedule` blocks so numbered items inside Schedules do not generate duplicate Section/Rule IDs.
  - Preserves alphabetic suffixes (`43A`, `66A`, `79A`), subsections, clauses, cross-page spans, and heuristic confidence + `ParserDiagnostics`.

## 8. Chunking Implementation

- `backend/app/services/ingestion/chunker.py` keeps each statutory provision intact when `<= 3200` chars and splits longer provisions at subsection (`(1)`, `(2)`, ...) or paragraph boundaries with deterministic IDs (`<SECTION_ID>_C01`) and SHA-256 `text_hash`.

## 9. Source Download & Validation Results

All 4 official PDFs are present in `data/raw/` and verified via `scripts/verify_sources.py`:

- `IT_ACT_2000.pdf`: Downloaded from `indiacode.gov.in`, valid PDF, 44 pages, `838,383` bytes.
- `DPDP_ACT_2023.pdf`: Preserved existing valid PDF, 21 pages, `182,082` bytes.
- `SPDI_RULES_2011.pdf`: Downloaded from `indiacode.gov.in`, valid PDF, 5 pages, `169,352` bytes.
- `DPDP_RULES_2025.pdf`: Preserved existing valid PDF, 41 pages, `2,492,944` bytes.

## 10. Actual Four-Document Ingestion Statistics

| Document ID       | Download   | Validation    | SHA-256                                                            |  Pages  | Extracted Pages | Parsed Provisions | Chunks  | Warnings                                                             |
| :---------------- | :--------- | :------------ | :----------------------------------------------------------------- | :-----: | :-------------: | :---------------: | :-----: | :------------------------------------------------------------------- |
| `IT_ACT_2000`     | downloaded | valid_pdf     | `003b3218fe399b293c73f6aef9ca52e5c1d080388c43fb0523572c1dc5f3d529` |   44    |       44        |        126        |   137   | Skipped front-matter/empty pages: `[1, 2, 3, 4, 5, 6]`               |
| `DPDP_ACT_2023`   | downloaded | valid_pdf     | `4deb23981d3010c8225a2ff6149e7243dc2268455b299e283afebdd7b72a7d15` |   21    |       21        |        45         |   52    | None                                                                 |
| `SPDI_RULES_2011` | downloaded | valid_pdf     | `de9a36eb53fef3146f73172bd6d0c791f158b20b35e4fbd6a3468d4595abe4a2` |    5    |        5        |         8         |    9    | None                                                                 |
| `DPDP_RULES_2025` | downloaded | valid_pdf     | `eabc7d05e013144615d78ddc0e8b9c9aac1920e814f4fad38ce6560951f5aa08` |   41    |       41        |        30         |   39    | Skipped 23 Hindi Gazette pages (1–23); parsed English statutory text |
| **Total**         | **4/4**    | **4/4 valid** | —                                                                  | **111** |     **111**     |      **209**      | **237** | —                                                                    |

## 11. Parser Warnings and Limitations

- `parse_confidence` is a heuristic structural indicator, not a calibrated statistical accuracy probability.
- `IT_ACT_2000.pdf` embeds IndiaCode amendment brackets (e.g., `1[electronic signatures]`) inside headings/text; preserved faithfully without altering statutory meaning.
- `DPDP_RULES_2025.pdf` is bilingual; Hindi pages 1–23 are retained in `PageExtraction` and skipped during English rule parsing.
- Commencement / amendment effective dates are not claimed until verified supporting notifications are ingested in later milestones.

## 12. API Routes

- `GET /api/health`
- `GET /api/documents`
- `GET /api/documents/{document_id}/sections` (search, `provision_type` filter, pagination)
- `GET /api/sections/{section_id}`
- `POST /api/research/ask`
- `GET /api/ingestion/status`
- `POST /api/ingestion/run`

## 13. Gemini Integration Status

- `backend/app/services/generation/gemini_service.py` is implemented using `google-genai` (`GeminiAnswerPayload` structured JSON schema, configurable `GEMINI_MODEL`, default `gemini-2.5-flash`, strict evidence-only system instructions).
- **Live execution status:** `GEMINI_API_KEY` is **not set** in the current environment (`gemini_configured: false`). Live generation is blocked until a key is supplied in `.env`; retrieval and `llm_not_configured` handling are verified live, and the full generation + citation-verification pipeline is verified with mocked Gemini in Pytest.

## 14. Research Pipeline Details

- `run_research_query` runs: input validation -> conservative domain screening -> identifier extraction -> SQLite FTS5 + exact identifier retrieval -> Gemini structured generation -> DB-backed `verify_citations` -> `Answer` & verified `Citation` persistence.

## 15. Citation Validation Results

- `verify_citations` validates section existence, `document_id` match, `provision_number` match, presence in `retrieved_section_ids`, page span match, and deduplication.
- Verified in unit tests (`test_citation_verifier_rules` and `test_research_pipeline_with_mock_gemini_and_citation_filtering`) that fabricated IDs (`FABRICATED_S999`), unretrieved sections, mismatched documents/numbers, and invalid page ranges are rejected and never persisted as `Citation` rows.

## 16. Frontend Functionality

- Editorial legal research workstation built on TanStack Start + Tailwind v4 OKLCH tokens:
  - `/` — Research workspace with query composer, suggested queries, answer card with claim-level citation pills, Evidence Panel, and Citation Drawer (`GET /api/sections/{id}`).
  - `/sources` — Registered primary documents with checksums, statuses, searchable/paginated provision list, and provision inspection drawer.
  - `/ingestion` — 5-stage per-document pipeline status, warnings, run/reprocess triggers, duplicate-run prevention, and honest backend-offline banner.

## 17. Tests Executed

- `python -m pytest -c backend/pytest.ini backend/tests -v`
- `npm test` (Vitest)
- `npx tsc --noEmit`
- `npm run lint`
- `npm run build`
- Live Uvicorn HTTP probe against `storage/niyam.db` (`/api/health`, `/api/documents`, `/api/sections/IT_ACT_2000_S43A`, `/api/research/ask`).

## 18. Test Results

- **Pytest:** **17 passed, 1 skipped** (`test_live_gemini_section_43a_research` skipped because `GEMINI_API_KEY` is unset).
- **Vitest:** **4 passed** (`src/test/app-routing.test.tsx`).
- **TypeScript (`tsc --noEmit`):** **0 errors**.
- **ESLint:** **0 errors** (6 pre-existing `react-refresh/only-export-components` warnings in `src/components/ui/*`).

## 19. Frontend Build Results

- `npm run build` (`vite build` + Nitro SSR/Cloudflare bundle): **Succeeded** (`.output/public` and `.output/server` built cleanly).

## 20. Known Blockers

1. `GEMINI_API_KEY` is not set in the local environment, so live Gemini LLM calls are unexecuted (pipeline tested via mocked Gemini and live offline/unconfigured fallback).
2. Hosted Lovable browser preview cannot execute the local Python FastAPI service (`localhost:8000`).

## 21. Exact Run Commands

```sh
# 1. Start Python FastAPI backend (http://127.0.0.1:8000)
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload

# 2. Start TanStack Start frontend (http://localhost:3000)
npm run dev -- --port 3000
```

## 22. Day 1 Checklist

- [x] Four primary documents registered, verified, and SHA-256 hashed
- [x] Page-aware PyMuPDF extraction (`PageExtraction`)
- [x] Document-specific Act & Rules legal section parser
- [x] Legal-aware deterministic chunker (`Chunk`)
- [x] All 8 database models preserved and tested
- [x] Basic retriever (exact identifier + SQLite FTS5 + lexical fallback)
- [x] Gemini structured generation service implemented & mocked-tested (live call requires `GEMINI_API_KEY`)
- [x] Database-backed citation verifier
- [x] FastAPI endpoints implemented and HTTP-verified
- [x] NIYAM TanStack Start frontend (`/`, `/sources`, `/ingestion`) built and verified
- [x] Pytest, Vitest, TypeScript, ESLint, and Vite build all passing
