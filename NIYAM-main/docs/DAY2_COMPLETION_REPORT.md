# NIYAM — Day 2 Completion Report

**Date:** 2026-12-17
**Branch:** `feature/day-2-hybrid-retrieval`

---

## A. Existing Code Preserved (Day 1 Baseline)

- Frontend TanStack Start architecture (`src/router.tsx`, `src/start.ts`, `src/server.ts`, `src/routes/__root.tsx`, `src/styles.css`, `src/components/ui/*`, `/sources`, `/ingestion`).
- Backend FastAPI + SQLAlchemy 2.0 schema (`Document`, `Section`, `Chunk`, `Thread`, `Answer`, `Citation`, `PageExtraction`, `LegalStatus`), `pdf_extractor.py`, `section_parser.py`, `download_service.py`, `source_registry.py`, and `gemini_service.py` (`google-genai`, `gemini-2.5-flash`).
- All 4 official statutory PDFs in `data/raw/` (`IT_ACT_2000.pdf`, `DPDP_ACT_2023.pdf`, `SPDI_RULES_2011.pdf`, `DPDP_RULES_2025.pdf`).

## B. New Day 2 Implementation

- [fts_index_manager.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/fts_index_manager.py) — Dedicated hash-tracked SQLite FTS5 manager for `sections_fts` and `chunks_fts`.
- [embedding_service.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/embedding_service.py) — Process-singleton CPU Sentence-Transformers embedding engine (`encode_document`, `encode_query`, local-cache-first loading, dimension & normalization validation).
- [vector_store.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/vector_store.py) — Persistent ChromaDB client (`storage/chroma/`, collection `niyam_legal_chunks_v1`, cosine distance, metadata filtering, manifest compatibility validation).
- [vector_index_manager.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/vector_index_manager.py) — Controlled SQLite → ChromaDB synchronization, stale-vector cleanup, rebuilds, and concurrency lock.
- [fusion.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/fusion.py) — Weighted Reciprocal Rank Fusion (`RRF_K=60`) with deduplication, deterministic tie-breaking, and parent-section diversity grouping.
- [hybrid_retriever.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/hybrid_retriever.py) — Canonical `RetrievalCandidate` / `HybridRetrievalResult` combining Exact Identifier, Chunk FTS5/lexical, and Semantic ChromaDB channels with degraded-mode fallback and timings.
- [closest_sections.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/retrieval/closest_sections.py) — Relevance-filtered closest provision suggestions for refused queries.
- [refusal_service.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/refusal_service.py) — Zero-LLM conservative domain screening and empirical evidence sufficiency assessment.
- [citation_formatter.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/services/citation_formatter.py) — Canonical DB-backed citation formatting (`[Document Short Title, Section/Rule X, PDF pp. Y–Z]`).
- [retrieval.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/app/api/routes/retrieval.py) — `GET /api/retrieval/status` and `POST /api/retrieval/reindex`.
- Frontend Day 2 modules: [RefusalPanel.tsx](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/src/components/research/RefusalPanel.tsx), [ClosestProvisions.tsx](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/src/components/research/ClosestProvisions.tsx), [RetrievalTrace.tsx](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/src/components/research/RetrievalTrace.tsx), and updates to `ResearchAnswer.tsx`, `EvidenceItem.tsx`, `EvidencePanel.tsx`, `CitationDrawer.tsx`, `src/routes/ingestion.tsx`, `src/lib/api.ts`.
- Benchmark & scripts: [day2_retrieval_benchmark.json](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/backend/tests/fixtures/day2_retrieval_benchmark.json), [evaluate_retrieval.py](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/scripts/evaluate_retrieval.py), [day2_retrieval_benchmark.json (report)](file:///c:/Users/manda/Downloads/NIYAM-main/build-it-better-main/reports/day2_retrieval_benchmark.json).

## C. Day 1 Enhancements

- **FTS5 synchronization & transaction isolation:** Removed DDL/DML and `session.commit()` from read-only retrieval in `basic_retriever.py`. Added `fts_sync_state` hash tracking in `fts_index_manager.py` so updated section/chunk text with unchanged row counts is accurately synchronized during ingestion/maintenance.
- **Identifier extraction bugfix:** Filtered 4-digit statutory years (`1900–2100`, e.g., `DPDP Rules 2025`) in `extract_legal_identifiers()` so year mentions are never treated as missing Rule numbers.
- **Section-aware chunking & page provenance:** Upgraded `chunker.py` (`day2_section_aware_v2`) to preserve `subsection_labels`, `clause_labels`, `chunker_version`, `parser_version`, safe word-boundary overlap only inside oversized unbroken clauses, and page-span narrowing (`exact_chunk_page_span` vs `provision_page_span`).
- **Eager loading fix:** Added `.unique()` on `Section` + `chunks` joinedload queries in `hybrid_retriever.py`.

## D. Vector Indexing Results

- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (CPU, L2-normalized, `384` dimensions)
- **Collection:** `niyam_legal_chunks_v1` (cosine distance) at `storage/chroma/`
- **Indexed Chunks:** `237 / 237` SQLite chunks indexed (`index_in_sync: true`, `index_compatible: true`, `degraded_mode: false`)
- **Corpus Hash:** `00df706b2d09eec3a690faef036ba81ead48dc6ded4afbefca38e8894efa4998`
- **Index Build Time:** `42,729.28 ms` (first-time model load + batch embedding + ChromaDB persistence)
- **Persistence & Rebuild:** Verified collection reopen across fresh instances, model/dimension mismatch detection, and stale-vector deletion when chunks are removed from SQLite.

## E. Retrieval Benchmark Results (24 Manually Reviewed Queries)

Executed via `python scripts/evaluate_retrieval.py --k 5` (`RRF_K=60`, `exact=3.0`, `lexical=1.0`, `semantic=1.0`; `20` answerable + `4` refusal-expected queries):

| Strategy                     | Precision@5 |  Recall@5  |    MRR     |   nDCG@5   | Exact ID Rate | Avg Latency (ms) |
| :--------------------------- | :---------: | :--------: | :--------: | :--------: | :-----------: | :--------------: |
| Baseline (`basic_retriever`) |   0.2900    |   0.8500   |   0.8475   |   0.7329   |    1.0000     |      13.38       |
| Semantic-only (`ChromaDB`)   |   0.2600    |   0.6833   |   0.6375   |   0.5441   |    0.3333     |      35.12       |
| **Hybrid RRF (Day 2)**       | **0.3200**  | **0.9250** | **0.9042** | **0.7824** |  **1.0000**   |    **48.61**     |

- **Refusal Metrics:** `refusal_true_positives = 4`, `refusal_false_positives = 0`, **`refusal_precision = 1.0`**, **`false_answer_rate = 0.0`**, **`failures = []`**.
- **Limitation:** This 24-query fixture is an internal Day 2 diagnostic set, not the larger Day 3 evaluation dataset; retrieval metrics measure source retrieval quality rather than legal interpretation accuracy.

## F. Citation Quality & Validation Results

- Canonical format `[Document Short Title, Section/Rule X, PDF pp. Y–Z]` assembled exclusively from SQLite records via `citation_formatter.py`.
- `citation_verifier.py` validates section existence, document ID, provision number, retrieved-context membership, optional `chunk_id` ownership (`chunk_section_mismatch`, `document_mismatch`), and page ranges.
- Verified in `test_day2_citation_and_refusal.py` that fabricated citations (`FAKE_S999`) and mismatched chunks fail verification and downgrade unsupported answers to `citation_validation_failed`.

## G. Refusal & Closest-Section Behaviour

- Supports `out_of_scope`, `no_evidence`, `insufficient_evidence`, `ambiguous_provision`, `citation_validation_failed`, `retrieval_unavailable`, and `generation_unavailable`.
- Out-of-scope and missing-identifier queries skip Gemini generation completely.
- Ambiguous bare identifiers (e.g., `"Explain Section 8"`) refuse with `ambiguous_provision` and surface both `IT_ACT_2000_S8` and `DPDP_ACT_2023_S8` as clearly labelled suggestions.
- Out-of-domain queries (`"Hindu Marriage Act divorce"`, `"masala chai recipe"`) return empty `closest_sections` without forcing irrelevant statutes.

## H. Real Application Verification (Live Pipeline Execution)

Executed against the live SQLite + ChromaDB corpus and user's configured Gemini API (`gemini-2.5-flash`):

1. **Exact identifier query** (_"What does Section 43A of the Information Technology Act deal with?"_): **Implemented and verified** — `answerable=True`, channels `['exact_identifier', 'fts5', 'semantic', 'rrf']`, verified citation `[IT Act, 2000, Section 43A, PDF pp. 21–22]`.
2. **Hybrid multi-document query** (_"What counts as sensitive personal data and what reasonable security practices apply?"_): **Implemented and verified** — `answerable=True`, channels `['fts5', 'semantic', 'rrf']`, `207.74 ms` retrieval, verified citations across both instruments: `IT_ACT_2000_S43A`, `SPDI_RULES_2011_R3` (`[IT SPDI Rules, 2011, Rule 3, PDF p. 2]`), and `SPDI_RULES_2011_R8` (`[IT SPDI Rules, 2011, Rule 8, PDF p. 5]`).
3. **Out-of-scope query** (_"What are the grounds for divorce and alimony under the Hindu Marriage Act?"_): **Implemented and verified** — refused cleanly (`out_of_scope`), `closest_sections=[]`, Gemini skipped.
4. **Missing-identifier query** (_"What does Section 999 of the Information Technology Act prescribe?"_): **Implemented and verified** — refused cleanly (`no_evidence`), Gemini skipped.
5. **Conceptual breach-notification query** (_"How should an organization notify individuals and the Board if personal data is leaked or breached?"_): Hybrid retrieval succeeded in `182.4 ms` (`['fts5', 'semantic', 'rrf']`, surfacing `DPDP_RULES_2025_R7` with similarity `0.61`, `DPDP_ACT_2023_S18`, `DPDP_ACT_2023_S27`); the live `gemini-2.5-flash` endpoint returned an external `503 UNAVAILABLE` high-demand error on both attempts, and the pipeline degraded gracefully (`status='generation_error'`) while preserving inspectable closest provisions.

## I. Test Summary

- **Pytest (`python -m pytest -c backend\pytest.ini backend\tests -v`):** **32 passed, 1 skipped** (opt-in live Gemini test gated by `RUN_LIVE_GEMINI_TESTS=1`).
- **Vitest (`npm test`):** **6 passed** (`src/test/app-routing.test.tsx`).
- **TypeScript (`npx tsc --noEmit`):** **0 errors**.
- **ESLint (`npm run lint`):** **0 errors** (6 pre-existing `react-refresh/only-export-components` warnings in `src/components/ui/*`).
- **Frontend Production Build (`npm run build`):** **Succeeded** (`.output/public` and `.output/server`).

## J. Status Matrix & Known Limitations

- **Implemented and verified:** FTS5 hash-sync (`sections_fts` + `chunks_fts`), section-aware chunking + page precision, Sentence-Transformers CPU embeddings, persistent ChromaDB (`niyam_legal_chunks_v1`), weighted RRF hybrid retrieval, degraded-mode fallback, canonical citation formatting, chunk-level citation verification, structured refusal + closest-section suggestions, 24-query retrieval benchmark, TanStack Start Day 2 UI.
- **External runtime dependency:** Live Gemini generation depends on upstream `gemini-2.5-flash` availability (`503 UNAVAILABLE` transient spikes observed on Google's API during testing; configurable via `GEMINI_MODEL` in `.env`).
- **First-time cold-start latency:** First query embedding in a fresh backend process loads `all-MiniLM-L6-v2` (~8.3s cold load on CPU); subsequent queries execute in ~130–210 ms end-to-end retrieval.

## K. Day 3 Recommendations

1. Build the official 40-question evaluation dataset and evaluation runner/dashboard.
2. Add multi-step tool-calling research orchestration (search → inspect provision → verify cross-references) and full multi-turn research thread UI + pinning + printable research notes.
3. Enrich commencement/legal-status tracking (`LegalStatus`) with verified Gazette commencement notifications (especially for DPDP Act 2023 & DPDP Rules 2025 effective dates).
