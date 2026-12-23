# NIYAM — Day 5 Retrieval, Generation & Citation Audit

**Audit Timestamp:** 2026-12-22T20:26:00+05:30  
**Scope:** Hybrid Retrieval (`Exact + FTS5 + ChromaDB + RRF`), `D3-025`, Citation Verification, Refusal Boundaries, Prompt Injection

---

## 1. Hybrid Retrieval Pipeline Verification

- **Exact Statutory Identifier Detection (`identifier_parser.py` & `hybrid_retriever.py`):** Recognizes Section/Rule numbers, alphabetic suffixes (`43A`, `66C`, `69A`), and document hints (`IT Act`, `DPDP Act`, `SPDI Rules`, `DPDP Rules`) with weighted RRF (`rrf_exact_weight=3.0`).
- **Synchronized FTS5 (`fts_index_manager.py`):** `sections_fts` and `chunks_fts` track row hashes without side-effect transaction commits during retrieval, falling back gracefully to SQLite lexical matching if FTS5 is disabled.
- **Dense Semantic Search (`vector_store.py`, `vector_index_manager.py`):** `sentence-transformers/all-MiniLM-L6-v2` (384-dim) in ChromaDB (`237/237` indexed chunks), enforcing embedding compatibility and entering explicit `degraded_mode` if unavailable.
- **Reciprocal Rank Fusion (`rrf_k=60`):** Fuses exact, FTS5, and semantic ranks plus `rrf_doc_hint_weight=0.35`, enforcing per-section diversity.

---

## 2. Retrieval Comparison & `D3-025` Regression Check

- **Latest Retrieval-Only Run (`eval_20261222T144358Z_2d6f1330`):**
  - `40/40 passed`, `0` failed, `0` errors.
  - `primary_recall_at_5 = 0.9844`, `primary_recall_at_8 = 1.0`, `mrr = 0.8109`, `ndcg_at_5 = 0.8389`, `exact_identifier_success_rate = 1.0`, `correct_refusal_rate = 1.0`.
- **Compatible Comparison vs Early Day 4 Baseline (`eval_20261221T141120Z_de04232b` -> `eval_20261222T144358Z_2d6f1330`):**
  - `comparable = True`
  - `primary_recall_at_5`: `+0.0625` (`+6.25%`)
  - `primary_recall_at_8`: `+0.0156` (`+1.56%`)
  - `full_primary_recall_rate_at_8`: `+0.0312` (`+3.12%`)
- **`D3-025` Status Across Runs:**
  - Early Day 4 (`de04232b`): `failed` (`R@5 = 0.5`, `MRR = 1.0`).
  - Post-Day-4 RRF Tuning (`704a4884`..`253df27b` and latest `2d6f1330`): **`passed`** (`R@5 = 1.0`, `MRR = 1.0`) with zero regressions across the remaining `39` questions.

---

## 3. Citation Verification, Refusal & Day 5 Schedule Fix

- **Citation Pipeline (`citation_verifier.py`):**
  1. Verifies every cited `section_id` exists in SQLite `sections` and belongs to an accessible document.
  2. Cross-checks against retrieved evidence (`verified_source_reference`) and drops ungrounded/fabricated citations cleanly.
  3. Links individual claims (`verify_claims_support()`) and counts unsupported claims (`0/107` unsupported in latest 40-question live run).
  4. Formats canonical `[Act/Rules, Section/Rule, PDF pp. X-Y]` citations with direct source excerpts.
- **Refusal & Security Boundaries (`refusal_service.py`, `test_day2_citation_and_refusal.py`, `test_security_and_validation.py`):**
  - Out-of-scope, missing provision, ambiguous provision, insufficient evidence, and prompt-injection payloads are refused cleanly or constrained to evidence-only grounding.
  - Closest candidate provisions (`ClosestSectionResponse`) carry `suggestion_only: true` and are rendered strictly as exploratory suggestions, never as legal support.
  - Effective-date / commencement discipline (`SYSTEM_INSTRUCTIONS`) prohibits claiming current effectiveness without official legal-status metadata.
- **Day 5 Full-Schedule Context Fix (`research_pipeline.py:_fused_to_llm_passages`):** Supplies deduplicated complete `Section.full_text` (up to `6,000` chars) to the LLM when a short/split schedule or section appears in `final_evidence`, fixing `D3-032` (`DPDP_RULES_2025_SCHTHIRD_SCHEDULE`) so live full-answer generation sees the entire schedule table rather than just its header chunk.
