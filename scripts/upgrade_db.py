from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.database import create_database_engine  # noqa: E402
from app.database.migrations import get_migration_status, upgrade_database  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Upgrade NIYAM SQLite database schema safely.")
    parser.add_argument("--database-url", type=str, default=None, help="Override SQLAlchemy database URL.")
    parser.add_argument("--check", action="store_true", help="Inspect migration status without applying changes.")
    args = parser.parse_args()

    target_engine = create_database_engine(args.database_url)
    if args.check:
        status = get_migration_status(target_engine)
        print(json.dumps(status, indent=2))
        return 0 if status["up_to_date"] else 1

    applied = upgrade_database(target_engine)
    status = get_migration_status(target_engine)
    print(json.dumps({"newly_applied": applied, **status}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
