from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_PATH = PROJECT_ROOT / "backend" / "tests" / "fixtures" / "day3_legal_evaluation_40.json"
EVAL_REPORTS_DIR = PROJECT_ROOT / "reports" / "evaluations"
JSON_OUT_PATH = PROJECT_ROOT / "reports" / "day5_manual_audit_20.json"
MD_WORKSHEET_PATH = PROJECT_ROOT / "docs" / "DAY5_MANUAL_AUDIT_WORKSHEET.md"
MD_LEGAL_REVIEW_PATH = PROJECT_ROOT / "docs" / "DAY5_MANUAL_LEGAL_REVIEW.md"

TARGET_CASE_IDS = [
    "D3-001",  # IT Act S43A
    "D3-002",  # IT Act S66C
    "D3-003",  # IT Act S69A
    "D3-004",  # IT Act S79
    "D3-006",  # DPDP Act S6
    "D3-007",  # DPDP Act S8
    "D3-008",  # DPDP Act S9
    "D3-010",  # DPDP Act S17
    "D3-011",  # SPDI Rule 4
    "D3-012",  # SPDI Rule 5
    "D3-014",  # DPDP Rules Rule 6
    "D3-015",  # DPDP Rules Rule 7
    "D3-032",  # DPDP Rules Third Schedule
    "D3-019",  # Cross-instrument / conceptual
    "D3-022",  # Cross-instrument / multi-section
    "D3-025",  # Conceptual paraphrase
    "D3-028",  # Multi-section legal reasoning
    "D3-035",  # Ambiguous provision
    "D3-038",  # Out-of-scope or unanswerable
    "D3-040",  # Missing / outside corpus
]


def _load_latest_reports() -> tuple[dict[str, dict] | None, dict[str, dict] | None]:
    if not EVAL_REPORTS_DIR.exists():
        return None, None
    files = sorted(EVAL_REPORTS_DIR.glob("eval_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    llm_rep = None
    ret_rep = None
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        cases_map = {str(c.get("case_id")): c for c in data.get("cases", []) if isinstance(c, dict)}
        if not cases_map:
            continue
        if data.get("run_llm") and data.get("status") != "failed" and llm_rep is None:
            llm_rep = {"meta": data, "cases": cases_map}
        if data.get("mode") == "retrieval_only" and ret_rep is None:
            ret_rep = {"meta": data, "cases": cases_map}
        if llm_rep is not None and ret_rep is not None:
            break
    return llm_rep, ret_rep


def build_worksheet() -> dict[str, object]:
    dataset = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in dataset.get("cases", [])}
    selected = [by_id[cid] for cid in TARGET_CASE_IDS if cid in by_id]
    if len(selected) < 20:
        seen = {c["id"] for c in selected}
        for c in dataset.get("cases", []):
            if c["id"] not in seen:
                selected.append(c)
                seen.add(c["id"])
            if len(selected) == 20:
                break

    llm_rep, ret_rep = _load_latest_reports()
    items: list[dict[str, object]] = []
    for idx, case in enumerate(selected, start=1):
        cid = case["id"]
        llm_case = (llm_rep["cases"].get(cid) if llm_rep else None) or {}
        ret_case = (ret_rep["cases"].get(cid) if ret_rep else None) or {}
        recorded = llm_case if (llm_case.get("actual_answer") and llm_case.get("execution_status") == "completed") else ret_case

        verified_cits = recorded.get("verified_citations", []) or []
        claims = recorded.get("claims", []) or []
        retrieved = recorded.get("retrieved_evidence", []) or []

        official_docs = list(
            dict.fromkeys(
                [c.get("document_title") for c in verified_cits if c.get("document_title")]
                or [
                    ev.get("document_id")
                    for ev in retrieved[:2]
                    if ev.get("document_id")
                ]
            )
        )
        pdf_pages = list(
            dict.fromkeys(
                [
                    f"pp. {c.get('page_start')}-{c.get('page_end')}"
                    if c.get("page_start") != c.get("page_end")
                    else f"p. {c.get('page_start')}"
                    for c in verified_cits
                    if c.get("page_start") is not None
                ]
                or [
                    f"pp. {ev.get('page_start')}-{ev.get('page_end')}"
                    for ev in retrieved[:2]
                    if ev.get("page_start") is not None
                ]
            )
        )
        excerpts = [
            str(c.get("excerpt")).strip()
            for c in verified_cits
            if c.get("excerpt")
        ]
        source_excerpt = " | ".join(excerpts)[:600] if excerpts else ""

        supported_count = sum(1 for cl in claims if cl.get("supported"))
        claim_summary = (
            f"{supported_count}/{len(claims)} claims linked to verified citations"
            if claims
            else ("Refusal / no claims" if not recorded.get("actual_answerable") else "No claims recorded")
        )
        cit_verif_summary = (
            ", ".join(
                f"{c.get('section_id')}: {c.get('verification_status')}" for c in verified_cits
            )
            or ("No citations (refusal/retrieval-only)" if not verified_cits else "")
        )

        has_llm_ans = bool(llm_case.get("actual_answer") and llm_case.get("execution_status") == "completed")
        items.append(
            {
                "audit_number": idx,
                "case_id": cid,
                "category": case["category"],
                "difficulty": case["difficulty"],
                "question": case["question"],
                "expected_answerable": case["expected_answerable"],
                "expected_primary_section_ids": case.get("expected_primary_section_ids", []),
                "accepted_secondary_section_ids": case.get("accepted_secondary_section_ids", []),
                "source_evaluation_run_id": (
                    llm_rep["meta"].get("run_id")
                    if has_llm_ans and llm_rep
                    else (ret_rep["meta"].get("run_id") if ret_rep else None)
                ),
                "system_output_status": (
                    "llm_answer_recorded"
                    if has_llm_ans
                    else "pending_live_llm_answer_retrieval_only_recorded"
                ),
                "actual_answerable": recorded.get("actual_answerable"),
                "actual_refusal_reason": recorded.get("actual_refusal_reason"),
                "recorded_answer_or_refusal": recorded.get("actual_answer") or "",
                "official_documents": official_docs,
                "pdf_pages": pdf_pages,
                "source_excerpt": source_excerpt,
                "verified_citations": [
                    c.get("canonical_citation") or c.get("section_id")
                    for c in verified_cits
                ],
                "citation_verification_summary": cit_verif_summary,
                "claim_support_summary": claim_summary,
                "retrieved_top_section_ids": [
                    ev.get("section_id") for ev in retrieved[:5]
                ],
                "human_review": {
                    "status": "pending",
                    "reviewer_name": None,
                    "reviewed_at": None,
                    "verdict": None,  # pass | partial | fail
                    "statutory_interpretation_accurate": None,
                    "citations_verified_accurate": None,
                    "claims_supported_by_text": None,
                    "refusal_appropriate": None,
                    "correction_notes": "",
                },
            }
        )

    payload = {
        "worksheet_id": "niyam_day5_manual_legal_audit_20",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_id": dataset.get("dataset_id"),
        "dataset_version": dataset.get("dataset_version"),
        "total_items": len(items),
        "review_completion": {
            "pending": len(items),
            "completed": 0,
            "note": "Manual human legal review has NOT yet been completed. Do not mark pending items as verified.",
        },
        "items": items,
    }

    JSON_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_lines = [
        "# NIYAM — Day 5 Manual Legal Review Worksheet (20 Questions)",
        "",
        f"- **Generated:** `{payload['generated_at']}`",
        f"- **Dataset:** `{payload['dataset_id']}` v{payload['dataset_version']}",
        f"- **Total Review Items:** {len(items)}",
        "- **Human Review Status:** **PENDING (0 / 20 human-verified)** — This worksheet prepares recorded system outputs and statutory provenance for manual human review against original government PDFs in `data/raw/`. Nothing here is auto-approved.",
        "",
        "## Review Instructions",
        "",
        "Compare each recorded output against the corresponding official PDF in `data/raw/` and fill in Reviewer Decision (`pass` / `partial` / `fail`) plus Correction Notes.",
        "",
        "---",
        "",
    ]

    for item in items:
        expected = ", ".join(item["expected_primary_section_ids"]) or "None (Refusal expected)"
        cites = ", ".join(item["verified_citations"]) or "None recorded"
        docs = ", ".join(item["official_documents"]) or "Corpus lookup pending"
        pages = ", ".join(item["pdf_pages"]) or "N/A"
        excerpt = item["source_excerpt"] or "No verified citation excerpt recorded (refusal or pending live LLM answer)."
        ans = (item["recorded_answer_or_refusal"] or "").strip() or "_No live LLM answer recorded yet for this case._"
        md_lines.extend(
            [
                f"### {item['audit_number']}. `{item['case_id']}` ({item['category']} · {item['difficulty']})",
                f"- **Question:** {item['question']}",
                f"- **Expected Provisions:** `{expected}` (Expected answerable: `{item['expected_answerable']}`)",
                f"- **Source Evaluation Run:** `{item['source_evaluation_run_id'] or 'none'}` (`{item['system_output_status']}`)",
                f"- **Generated Answer / Refusal:** {ans}",
                f"- **Actual Citations:** `{cites}`",
                f"- **Official Document(s):** {docs}",
                f"- **PDF Page(s):** `{pages}`",
                f"- **Source Excerpt:** {excerpt}",
                f"- **Citation Verification:** {item['citation_verification_summary']}",
                f"- **Claim Support Check:** {item['claim_support_summary']}",
                "- **Reviewer Decision (`pending` until human review):** **`pending`** (`pass` / `partial` / `fail`: `________`)",
                "- **Correction Notes:** `________________________________________`",
                "",
            ]
        )

    content = "\n".join(md_lines)
    MD_LEGAL_REVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
    MD_LEGAL_REVIEW_PATH.write_text(content, encoding="utf-8")
    MD_WORKSHEET_PATH.write_text(content, encoding="utf-8")
    return payload


if __name__ == "__main__":
    out = build_worksheet()
    print(
        json.dumps(
            {
                "total_items": out["total_items"],
                "json_path": str(JSON_OUT_PATH),
                "legal_review_md": str(MD_LEGAL_REVIEW_PATH),
                "worksheet_md": str(MD_WORKSHEET_PATH),
            },
            indent=2,
        )
    )
