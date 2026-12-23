from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ingestion.download_service import download_all, download_source
from app.services.ingestion.source_registry import SOURCE_BY_ID


def _print_report(records: list[dict[str, object]]) -> None:
    print("\nNIYAM Source Download Report")
    print("=" * 72)
    for rec in records:
        doc_id = rec.get("document_id")
        dl = rec.get("download_status")
        val = rec.get("validation_status")
        pages = rec.get("page_count")
        sha = rec.get("sha256")
        print(f"- {doc_id}: download={dl}, validation={val}, pages={pages}, sha256={sha}")
        print(f"    extraction={rec.get('extraction_status', 'pending')}, "
              f"parsing={rec.get('parsing_status', 'pending')}, "
              f"chunking={rec.get('chunking_status', 'pending')}, "
              f"persistence={rec.get('persistence_status', 'pending')}")
        warnings = rec.get("warnings") or []
        if warnings:
            print(f"    warnings={warnings}")
        if rec.get("manual_placement") and val != "valid_pdf":
            print(f"    manual: {rec['manual_placement']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download and validate official NIYAM statutory PDFs.")
    parser.add_argument("--doc", choices=list(SOURCE_BY_ID.keys()), help="Download only a specific document ID.")
    parser.add_argument("--force", action="store_true", help="Re-download even if a valid local PDF already exists.")
    parser.add_argument("--json", action="store_true", help="Output JSON report.")
    args = parser.parse_args()

    if args.doc:
        records = [download_source(SOURCE_BY_ID[args.doc])]
    else:
        records = download_all(force=args.force)

    if args.json:
        print(json.dumps(records, indent=2))
    else:
        _print_report(records)

    all_valid = all(rec.get("validation_status") == "valid_pdf" for rec in records)
    return 0 if all_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
