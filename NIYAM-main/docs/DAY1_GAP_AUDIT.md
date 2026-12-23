# NIYAM — Day 1 Gap Audit

**Audit Date:** 2026-12-16
**Project Root:** `build-it-better-main`

## 1. Existing Files Reviewed

### Frontend & Tooling

- `package.json` — TanStack Start (`@tanstack/react-start`), React 19, TanStack Query, Tailwind CSS v4, Radix UI, Lucide React, Vitest, ESLint, TypeScript 5.8.
- `vite.config.ts` — `@lovable.dev/vite-tanstack-config` with `tanstackStart.server.entry = "server"`.
- `vitest.config.ts` — jsdom environment, `src/test/setup.ts`.
- `tsconfig.json` — strict TypeScript (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noPropertyAccessFromIndexSignature`).
- `eslint.config.js` — ESLint + Prettier + React Hooks + React Refresh.
- `src/routes/__root.tsx` — Root shell with `QueryClientProvider`, `<Outlet />`, `HeadContent`, `Scripts`, Lovable placeholder metadata (`Lovable App`).
- `src/routes/index.tsx` — Lovable blank-page placeholder (`data-lovable-blank-page-placeholder="REMOVE_THIS"`).
- `src/router.tsx`, `src/routeTree.gen.ts`, `src/start.ts`, `src/server.ts` — TanStack Start routing and SSR error/CSRF middleware.
- `src/styles.css` — Tailwind v4 `@theme inline` tokens using `oklch` variables (default shadcn slate theme).
- `src/components/ui/*` — Full suite of Radix/shadcn UI primitives.
- `src/test/app-routing.test.tsx` — 1 passing route matching test for `/`.

### Backend & Data

- `backend/requirements.txt` — `fastapi`, `uvicorn`, `pydantic`, `SQLAlchemy`, `PyMuPDF`, `google-genai`, `python-dotenv`, `pytest`, `httpx`.
- `backend/app/config.py` — `PROJECT_ROOT`, dotenv loading, `Settings` dataclass.
- `backend/app/database/database.py` — SQLAlchemy engine, SQLite `PRAGMA foreign_keys=ON`, `SessionLocal`, `init_database`, `get_db`.
- `backend/app/database/models.py` — 8 SQLAlchemy models: `Document`, `Section`, `Chunk`, `Thread`, `Answer`, `Citation`, `PageExtraction`, `LegalStatus`.
- `backend/app/database/schemas.py` — Pydantic API schemas (`HealthResponse`, `DocumentResponse`, `SectionSummary`, `SectionDetail`, `ResearchAsk`, `ResearchResponse`, `IngestionStatusResponse`, `ErrorResponse`).
- `backend/app/services/ingestion/source_registry.py` — 4 `SourceSpec` definitions (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`).
- `backend/app/services/ingestion/download_service.py` — `validate_pdf`, `download_source`, `download_all`, `read_manifest`.
- `data/raw/DPDP_ACT_2023.pdf` — Valid PDF, 21 pages, SHA-256 `4deb23981d3010c8225a2ff6149e7243dc2268455b299e283afebdd7b72a7d15`.
- `data/raw/DPDP_RULES_2025.pdf` — Valid PDF, 41 pages (bilingual Gazette: Hindi pp. 1–23, English pp. 24–41), SHA-256 `eabc7d05e013144615d78ddc0e8b9c9aac1920e814f4fad38ce6560951f5aa08`.

## 2. Baseline Verification Results (Pre-Edit)

- `npm test` (Vitest): **PASS** (1/1 test in `src/test/app-routing.test.tsx`).
- `npx tsc --noEmit`: **PASS** (0 errors).
- `npm run lint`: **PASS** (0 errors, 6 pre-existing `react-refresh/only-export-components` warnings in `src/components/ui/*`).
- `GEMINI_API_KEY`: Not set in environment.
- `PyMuPDF`: Installed during audit (`1.28.2`); `node_modules` installed via `npm install`.

## 3. Gap Matrix (Requirement vs. Current State)

| Area                         |   Exists?   | Complete? | Connected? | Defects / Gaps Found                                                                                                                                                                                                                                                                                                                            |
| :--------------------------- | :---------: | :-------: | :--------: | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Config & DB Path             |     Yes     |  Partial  |  Partial   | `DATABASE_URL` defaults to CWD-relative `sqlite:///./storage/niyam.db` instead of `PROJECT_ROOT`-anchored path; `CORS_ORIGINS` only defaults to `:5173` (needs `:3000` too).                                                                                                                                                                    |
| Database Models & Init       |     Yes     |  Mostly   |     No     | All 8 models exist; `Document` lacks `page_count` and `warnings_json` fields expected by `DocumentResponse`; no DB initialization tests; no package `__init__.py` files.                                                                                                                                                                        |
| Source Registry & Downloader |     Yes     |  Partial  |     No     | `IT_ACT_2000.pdf` and `SPDI_RULES_2011.pdf` missing; `download_all` unlinks existing file before replacement download; redirect validation checks only final host via `split("/")` rather than explicit allow-list on all hops; no `scripts/download_sources.py` or `scripts/verify_sources.py`; no supporting notification metadata structure. |
| PDF Extractor                |     No      |    No     |     No     | `pdf_extractor.py` does not exist. Must handle PyMuPDF page-by-page extraction, marginal notes / blocks, empty/image-only pages, warnings, content hashes.                                                                                                                                                                                      |
| Section Parser               |     No      |    No     |     No     | `section_parser.py` does not exist. Must provide document-specific profiles (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`), bilingual Gazette filtering (Hindi pp. 1–23 vs English pp. 24–41 in DPDP Rules), cross-page spans, alphabetic suffixes, diagnostics.                                                        |
| Legal Chunker                |     No      |    No     |     No     | `chunker.py` does not exist. Must preserve provision boundaries, split long provisions at subsection boundaries, produce deterministic IDs and hashes.                                                                                                                                                                                          |
| Ingestion Orchestrator       |     No      |    No     |     No     | `ingestion_service.py` does not exist. Must coordinate extraction -> parsing -> chunking -> DB persistence with SHA-256 idempotency and per-document isolation.                                                                                                                                                                                 |
| Basic Retriever              |     No      |    No     |     No     | `basic_retriever.py` does not exist. Must support exact identifier lookup, SQLite FTS5 with lexical fallback, document filter, scoring.                                                                                                                                                                                                         |
| Gemini Service & Verifier    |     No      |    No     |     No     | `gemini_service.py`, `citation_verifier.py`, `research_pipeline.py` do not exist.                                                                                                                                                                                                                                                               |
| FastAPI App & Routes         |     No      |    No     |     No     | `backend/app/main.py` and `backend/app/api/routes/*` do not exist.                                                                                                                                                                                                                                                                              |
| Frontend NIYAM UI            | Placeholder |    No     |     No     | `src/routes/index.tsx` is Lovable blank placeholder; missing `/sources`, `/ingestion`, AppShell, Research workspace, Evidence panel, Citation drawer, typed API client.                                                                                                                                                                         |
| Tests & Docs                 |   Minimal   |    No     |     No     | Zero Pytest backend tests; `README.md` is Lovable placeholder; `.env.example` missing; `.gitignore` missing Python/env/storage rules.                                                                                                                                                                                                           |

## 4. Planned Modifications

1. **Stage B:** Anchor DB path to `PROJECT_ROOT` in `config.py` / `database.py`, add `page_count` & `warnings_json` to `Document`, add supporting notification metadata in `source_registry.py`, harden `download_service.py` redirect allow-list and safe file replacement, create `scripts/download_sources.py` and `scripts/verify_sources.py`, and attempt download of `IT_ACT_2000.pdf` and `SPDI_RULES_2011.pdf`.
2. **Stage C–E:** Implement `pdf_extractor.py`, `section_parser.py`, `chunker.py`, `ingestion_service.py`.
3. **Stage F–G:** Implement `basic_retriever.py`, `gemini_service.py`, `citation_verifier.py`, `research_pipeline.py`, and FastAPI routes (`health.py`, `documents.py`, `research.py`, `ingestion.py`, `main.py`).
4. **Stage H:** Build NIYAM TanStack Start UI (`__root.tsx`, `styles.css`, `src/lib/api.ts`, modular components under `src/components/{layout,research,evidence,documents,ingestion}`, and routes `/`, `/sources`, `/ingestion`).
5. **Stage I:** Run full Pytest suite, Vitest, TypeScript check, ESLint, Vite build, real corpus ingestion, update `README.md`, `.env.example`, `.gitignore`, this gap audit, and write `docs/DAY1_COMPLETION_REPORT.md`.

## 5. Day 1 Acceptance Checklist (Final Verified State)

- [x] Four primary documents registered, downloaded, and SHA-256 verified
- [x] Page-aware PDF extraction (`PageExtraction`)
- [x] Document-specific Act/Rules legal section parser
- [x] Deterministic legal-aware chunker
- [x] Database schema & integrity tests
- [x] Basic retriever + Gemini structured generation + citation verifier + research pipeline (live Gemini skipped when `GEMINI_API_KEY` is unset; mocked pipeline verified)
- [x] FastAPI endpoints (`/api/health`, `/api/documents`, `/api/documents/{id}/sections`, `/api/sections/{id}`, `/api/research/ask`, `/api/ingestion/run`, `/api/ingestion/status`)
- [x] NIYAM TanStack Start frontend (`/`, `/sources`, `/ingestion`)
- [x] All Python unit tests (17 passed, 1 skipped), Vitest (4 passed), TypeScript (`tsc --noEmit`), ESLint (0 errors), and Vite/Nitro build passing
