# NIYAM — Day 5 Full-Answer 40-Question Evaluation Report

**Run ID:** `eval_20261222T144719Z_a54c3cd9`  
**Timestamp:** `2026-12-22T14:47:19Z` → `2026-12-22T14:55:30Z` (`8m 10s` elapsed)  
**Dataset:** `niyam_day3_legal_evaluation` v1.0 (`sha256: a8ebab655ce3...`, `40` cases)  
**Provider / Model:** `gemini` / `gemini-2.5-flash` | **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2`  
**Thread Isolation:** Verified `persist_answer=False` during evaluation (zero pollution in `threads` or `answers`).

---

## 1. Headline Results (`40 / 40 Passed`)

| Metric                           | Value                        | Denominator / Meaning                                                                                                  | CEHPOINT Target                               |
| :------------------------------- | :--------------------------- | :--------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------- |
| **Execution Status**             | **`completed` (`40/40`)**    | `40` total cases (`32` answerable, `8` refusal), `0` failed, `0` errors, `0` skipped                                   | Complete non-skipped execution                |
| **Overall Citation Accuracy**    | **`89.36%` (`0.8936`)**      | `42` valid _and_ relevant citations / `47` total cited (`0` invalid, `0` unsupported claims across `107` total claims) | **>= 80% (`meets_cehpoint_80_target: true`)** |
| **Citation Existence Rate**      | **`100.0%` (`1.0000`)**      | `47 / 47` cited provisions verified in SQLite (`invalid_citation_count: 0`)                                            | 100% no fabricated sections                   |
| **Citation Relevance Precision** | **`94.01%` (`0.9401`)**      | Mean per-answer ratio of cited sections matching expected primary/accepted secondary IDs                               | Grounded relevant citations                   |
| **Primary Citation Recall**      | **`96.88%` (`0.9688`)**      | Mean per-answer recall of `expected_primary_section_ids` among verified citations                                      | Primary legal coverage                        |
| **Unsupported Claim Rate**       | **`0.0%` (`0 / 107`)**       | `0` unsupported claims across `107` total generated claims                                                             | Minimal ungrounded claims                     |
| **Answerability Accuracy**       | **`100.0%` (`40 / 40`)**     | `32 / 32` answerable answered + `8 / 8` unanswerable refused (`0` false refusals, `0` false answers)                   | 100% refusal discipline                       |
| **Refusal Reason Accuracy**      | **`100.0%` (`8 / 8`)**       | Exact match on expected refusal reasons + `closest_section_recall = 1.0`                                               | Honest refusals                               |
| **Retrieval Quality (Same Run)** | **`R@5=98.44%`, `R@8=100%`** | `MRR=0.8109`, `nDCG@5=0.8389`, `exact_identifier_success_rate=1.0`                                                     | High primary recall                           |

---

## 2. Mode Separation & Incompatible Comparison Guard

- Comparing `eval_20261222T144358Z_2d6f1330` (`retrieval_only`) against `eval_20261222T144719Z_a54c3cd9` (`full_answer`) cleanly returns `comparable: false` with explicit warnings (`"Run modes differ (retrieval_only vs full_answer)."`, `"One run used LLM generation while the other was retrieval-only."`).
- `retrieval_only` mode never fakes citation accuracy (`overall_citation_accuracy = null`, rendered as `N/A`).
- Full per-case evidence ranks, claim verification lists, and verified citations are persisted in `reports/evaluations/eval_20261222T144719Z_a54c3cd9.json`.
