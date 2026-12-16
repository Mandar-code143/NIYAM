from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ingestion.download_service import verify_all, verify_source
from app.services.ingestion.source_registry import SOURCE_BY_ID


def _print_report(records: list[dict[str, object]]) -> None:
    print("\nNIYAM Source Verification Report")
    print("=" * 72)
    for rec in records:
        doc_id = rec.get("document_id")
        print(
            f"- {doc_id}: registered={rec.get('registered')}, "
            f"download={rec.get('download_status')}, "
            f"validation={rec.get('validation_status')}, "
            f"pages={rec.get('page_count')}, "
            f"sha256={rec.get('sha256')}"
        )
        print(
            f"    extraction={rec.get('extraction_status')}, "
            f"parsing={rec.get('parsing_status')}, "
            f"chunking={rec.get('chunking_status')}, "
            f"persistence={rec.get('persistence_status')}"
        )
        warnings = rec.get("warnings") or []
        if warnings:
            print(f"    warnings={warnings}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify local NIYAM statutory PDFs and update source_manifest.json.")
    parser.add_argument("--doc", choices=list(SOURCE_BY_ID.keys()), help="Verify only a specific document ID.")
    parser.add_argument("--json", action="store_true", help="Output JSON report.")
    args = parser.parse_args()

    if args.doc:
        records = [verify_source(SOURCE_BY_ID[args.doc])]
    else:
        records = verify_all()

    if args.json:
        print(json.dumps(records, indent=2))
    else:
        _print_report(records)

    all_valid = all(rec.get("validation_status") == "valid_pdf" for rec in records)
    return 0 if all_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
