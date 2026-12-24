from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database.database import SessionLocal  # noqa: E402
from app.database.models import Document, Section  # noqa: E402

DEFAULT_FIXTURE = get_settings().eval_fixture_path
DEFAULT_REPORT = PROJECT_ROOT / "reports" / "day3_evaluation_validation.json"

EXPECTED_CATEGORY_COUNTS = {
    "exact_identifier": 8,
    "conceptual_paraphrase": 10,
    "cross_instrument": 8,
    "definitions_and_schedules": 6,
    "ambiguous_provision": 4,
    "out_of_scope_or_unanswerable": 4,
}
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}
ALLOWED_REFUSAL_REASONS = {
    "out_of_scope",
    "no_evidence",
    "insufficient_evidence",
    "ambiguous_provision",
}


def validate_day3_dataset(session: Session, fixture_path: Path = DEFAULT_FIXTURE) -> dict[str, object]:
    if not fixture_path.is_file():
        raise FileNotFoundError(
            f"Evaluation dataset not found at '{fixture_path}'. "
            "Run '.\\.venv\\Scripts\\python.exe scripts\\bootstrap_evaluation_data.py' to download and verify it."
        )
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    cases = payload.get("cases")
    errors: list[str] = []

    if not isinstance(cases, list):
        raise ValueError("Dataset JSON must contain a 'cases' array.")

    if payload.get("total_questions") != 40 or len(cases) != 40:
        errors.append(
            f"Expected exactly 40 cases (header={payload.get('total_questions')}, actual={len(cases)})."
        )

    db_docs = {d.id: d for d in session.scalars(select(Document)).all()}
    db_sections = {s.id: s for s in session.scalars(select(Section)).all()}

    for doc_id in payload.get("corpus_documents", []):
        if doc_id not in db_docs:
            errors.append(f"Declared corpus document '{doc_id}' is missing from SQLite documents table.")

    seen_ids: set[str] = set()
    seen_questions: set[str] = set()
    category_counts: Counter[str] = Counter()
    instruments_covered: set[str] = set()

    for idx, case in enumerate(cases, start=1):
        cid = str(case.get("id", "")).strip()
        if not cid:
            errors.append(f"Case #{idx} is missing an id.")
            continue
        if cid in seen_ids:
            errors.append(f"Duplicate case id: '{cid}'.")
        seen_ids.add(cid)

        q_raw = str(case.get("question", "")).strip()
        q_norm = " ".join(q_raw.lower().split())
        if not q_norm:
            errors.append(f"{cid}: missing question text.")
        elif q_norm in seen_questions:
            errors.append(f"{cid}: duplicate normalized question text '{q_raw}'.")
        seen_questions.add(q_norm)

        category = case.get("category")
        if category not in EXPECTED_CATEGORY_COUNTS:
            errors.append(f"{cid}: invalid category '{category}'.")
        else:
            category_counts[category] += 1

        difficulty = case.get("difficulty")
        if difficulty not in ALLOWED_DIFFICULTIES:
            errors.append(f"{cid}: invalid difficulty '{difficulty}'.")

        answerable = case.get("expected_answerable")
        refusal_reason = case.get("expected_refusal_reason")
        primary = list(case.get("expected_primary_section_ids") or [])
        secondary = list(case.get("accepted_secondary_section_ids") or [])
        closest = list(case.get("expected_closest_section_ids") or [])
        source_pages = list(case.get("source_pages") or [])

        if answerable is True:
            if refusal_reason is not None:
                errors.append(f"{cid}: answerable case must not have expected_refusal_reason '{refusal_reason}'.")
            if not primary:
                errors.append(f"{cid}: answerable case has empty expected_primary_section_ids.")
        elif answerable is False:
            if refusal_reason not in ALLOWED_REFUSAL_REASONS:
                errors.append(f"{cid}: refusal case has invalid expected_refusal_reason '{refusal_reason}'.")
            if primary or secondary:
                errors.append(f"{cid}: refusal case must not declare primary/secondary expected answers.")
        else:
            errors.append(f"{cid}: expected_answerable must be boolean.")

        # Check duplicates within lists & overlap between primary and secondary
        for label, group in [
            ("expected_primary_section_ids", primary),
            ("accepted_secondary_section_ids", secondary),
            ("expected_closest_section_ids", closest),
        ]:
            if len(group) != len(set(group)):
                errors.append(f"{cid}: duplicate section IDs found in {label}.")
            for sec_id in group:
                sec = db_sections.get(sec_id)
                if sec is None:
                    errors.append(f"{cid}: unknown section_id '{sec_id}' in {label}.")
                else:
                    instruments_covered.add(sec.document_id)

        overlap = set(primary) & set(secondary)
        if overlap:
            errors.append(f"{cid}: primary and secondary expected IDs overlap: {sorted(overlap)}.")

        # Validate declared source_pages match stored section metadata
        referenced_sections = [db_sections[sid] for sid in (primary + secondary + closest) if sid in db_sections]
        for sp in source_pages:
            doc_id = sp.get("document_id")
            p_start = sp.get("page_start")
            p_end = sp.get("page_end")
            if doc_id not in db_docs:
                errors.append(f"{cid}: source_pages references unknown document '{doc_id}'.")
                continue
            if not isinstance(p_start, int) or not isinstance(p_end, int) or p_start < 1 or p_end < p_start:
                errors.append(f"{cid}: invalid page range {p_start}–{p_end} in source_pages.")
                continue
            matching_secs = [
                sec for sec in referenced_sections
                if sec.document_id == doc_id and sec.page_start == p_start and sec.page_end == p_end
            ]
            if not matching_secs:
                errors.append(
                    f"{cid}: source_pages entry ({doc_id}, {p_start}–{p_end}) does not match stored section metadata."
                )

    for cat, expected_n in EXPECTED_CATEGORY_COUNTS.items():
        if category_counts.get(cat, 0) != expected_n:
            errors.append(
                f"Category '{cat}' expected {expected_n} questions, found {category_counts.get(cat, 0)}."
            )

    missing_instruments = set(payload.get("corpus_documents", [])) - instruments_covered
    if missing_instruments:
        errors.append(f"Instruments not represented in evaluation expectations: {sorted(missing_instruments)}.")

    try:
        rel_fixture = str(fixture_path.resolve().relative_to(PROJECT_ROOT.resolve())).replace("\\", "/")
    except ValueError:
        rel_fixture = str(fixture_path)
    return {
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "fixture_path": rel_fixture,
        "dataset_id": payload.get("dataset_id"),
        "dataset_version": payload.get("dataset_version"),
        "valid": len(errors) == 0,
        "total_cases": len(cases),
        "category_counts": dict(category_counts),
        "instruments_covered": sorted(instruments_covered),
        "error_count": len(errors),
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the Day 3 40-question legal evaluation dataset.")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    try:
        with SessionLocal() as session:
            result = validate_day3_dataset(session, args.fixture)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
