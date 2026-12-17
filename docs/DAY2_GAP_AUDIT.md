# NIYAM — Day 2 Gap Audit

**Audit Date:** 2026-12-17
**Branch:** `feature/day-2-hybrid-retrieval` (branched from `main` at Day 1 baseline `ed884f9`)

## 1. Existing Baseline Components Verified

- **Corpus & Ingestion (`backend/app/services/ingestion/`):**
  - 4 primary official PDFs in `data/raw/` (`IT_ACT_2000.pdf`, `DPDP_ACT_2023.pdf`, `SPDI_RULES_2011.pdf`, `DPDP_RULES_2025.pdf`), all SHA-256 verified.
  - `storage/niyam.db` populated with 4 `Document` rows, 209 `Section` rows, 237 `Chunk` rows, 111 `PageExtraction` rows, and 5 persisted `Answer` rows.
  - Baseline tests: 17 passed, 1 skipped in Pytest; 4 passed in Vitest. `GEMINI_API_KEY` is configured in `.env`.
- **Working Day 1 Pipeline:**
  - `pdf_extractor.py`, `section_parser.py`, `chunker.py`, `ingestion_service.py`
  - `basic_retriever.py` (exact identifier + `sections_fts` + lexical fallback)
  - `gemini_service.py` (`google-genai`, `gemini-2.5-flash`, structured Pydantic JSON output, 429/503 bounded retry)
  - `citation_verifier.py`, `research_pipeline.py`, FastAPI routes, and TanStack Start frontend (`/`, `/sources`, `/ingestion`).

## 2. Day 1 Weaknesses Discovered During Audit

1. **FTS5 Synchronization & Transaction Side Effects (`basic_retriever.py`):**
   - `_ensure_fts5_index()` compares only total row counts (`SELECT COUNT(*) FROM sections` vs `sections_fts`), so updated section text with unchanged row count is never detected.
   - `_ensure_fts5_index()` runs DDL/DML and `session.commit()` inside a read-only retrieval call, causing unintended transaction side effects on caller sessions.
   - Only `sections_fts` exists; there is no chunk-level `chunks_fts` index for canonical chunk-level RRF fusion.
2. **Chunking Provenance & Page-Span Precision (`chunker.py`):**
   - Multi-chunk provisions currently copy the entire provision's `page_start`..`page_end` onto every chunk without indicating whether the span is `exact_chunk_page_span` vs `provision_page_span`, and lacks explicit `chunker_version`, `parser_version`, `subsection_labels`, and overlap/benchmark tuning support.
3. **Weak Refusal & Domain Screening (`research_pipeline.py`):**
   - Scope screening relies only on a small regex blacklist (`_OUT_OF_DOMAIN_RE`) and has no calibrated evidence sufficiency check, structured refusal taxonomy (`out_of_scope`, `no_evidence`, `insufficient_evidence`, `ambiguous_provision`, `citation_validation_failed`, `retrieval_unavailable`, `generation_unavailable`), or closest-section suggestions.
4. **Citation Formatting & Chunk-Level Verification (`citation_verifier.py`):**
   - No canonical citation formatter (`[Document Short Title, Section/Rule X, PDF pp. Y–Z]`).
   - `CitationVerifier` does not verify optional `chunk_id` membership/ownership against `Section` and `Document`, nor enforce claim-level support downgrading when claims lack verified citations.

## 3. Day 2 Missing Components

- `backend/app/services/retrieval/fts_index_manager.py` (`sections_fts` + `chunks_fts` with hash-based sync outside read queries)
- `backend/app/services/retrieval/embedding_service.py` (`sentence-transformers/all-MiniLM-L6-v2` singleton on CPU, `encode_document`/`encode_query`, dimension/model metadata)
- `backend/app/services/retrieval/vector_store.py` (ChromaDB `PersistentClient` under `storage/chroma/`, collection `niyam_legal_chunks_v1`, cosine distance, metadata filtering, consistency/manifest validation)
- `backend/app/services/retrieval/vector_index_manager.py` (controlled SQLite -> ChromaDB sync, rebuild, stale/missing vector reconciliation, concurrency lock)
- `backend/app/services/retrieval/fusion.py` (Reciprocal Rank Fusion with configurable `RRF_K=60`, weights `3.0/1.0/1.0`, channel ranks, tie-breaking, parent-section diversity grouping)
- `backend/app/services/retrieval/hybrid_retriever.py` (canonical `RetrievalCandidate`, exact + chunk FTS5 + semantic + RRF + degraded-mode fallback + timings)
- `backend/app/services/retrieval/closest_sections.py` (calibrated suggestion-only closest provisions on refusal)
- `backend/app/services/refusal_service.py` (structured scope + evidence sufficiency assessment)
- `backend/app/services/citation_formatter.py` (canonical database-backed citation formatting)
- API additions: `GET /api/retrieval/status`, `POST /api/retrieval/reindex`, extended `ResearchResponse` (`closest_sections`, `refusal_message`, `canonical_citation`, `retrieval` diagnostics)
- Frontend additions: `RefusalPanel.tsx`, `ClosestProvisions.tsx`, `RetrievalTrace.tsx`, updates to `ResearchAnswer.tsx`, `EvidencePanel.tsx`, `CitationDrawer.tsx`, `src/lib/api.ts`
- Benchmark & tests: `backend/tests/fixtures/day2_retrieval_benchmark.json`, `scripts/evaluate_retrieval.py`, `reports/day2_retrieval_benchmark.json`, Day 2 Pytest & Vitest suites.

## 4. Risks & Validation Strategy

- **Model download / offline fallback:** If HuggingFace model download fails or ChromaDB is unhealthy, retrieval must degrade gracefully to Exact + FTS5/lexical without crashing the backend.
- **SQLite vs ChromaDB drift:** Maintain a vector index manifest and deterministic chunk IDs + text hashes so changed/deleted chunks reconcile cleanly.
- **Existing DB compatibility:** Keep `storage/niyam.db` intact; do not break existing `Document`/`Section`/`Chunk`/`Answer`/`Citation` tables or Day 1 tests.
- **Validation:** Run full Day 1 regression + new Day 2 unit/integration tests + `scripts/evaluate_retrieval.py` + live Gemini end-to-end checks + `npm test` / `tsc` / `eslint` / `vite build`.
