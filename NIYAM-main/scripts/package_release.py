from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import zipfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_VERSION = "1.0.0"

_INCLUDED_TOP_FILES = (
    "AGENTS.md",
    "README.md",
    "CHANGELOG.md",
    "LICENSE",
    ".env.example",
    ".gitignore",
    ".prettierrc",
    ".prettierignore",
    "components.json",
    "eslint.config.js",
    "index.html",
    "install.ps1",
    "install.bat",
    "start.ps1",
    "stop.ps1",
    "uninstall.ps1",
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "vite.config.ts",
    "vitest.config.ts",
)

_INCLUDED_DIRS = (
    "backend",
    "src",
    "public",
    "scripts",
    "docs",
    "data/raw",
    "data/manifests",
    "reports",
)

_EXCLUDED_PART_NAMES = {
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    ".venv",
    "venv",
    ".output",
    ".nitro",
    ".tanstack",
    ".git",
    "dist",
    "storage",
    "uploads",
}

_EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pyd", ".log", ".db", ".sqlite", ".sqlite3"}


def _should_exclude(rel: Path) -> bool:
    if any(part in _EXCLUDED_PART_NAMES for part in rel.parts):
        return True
    if rel.name == ".env" or (rel.name.startswith(".env.") and rel.name != ".env.example"):
        return True
    if rel.suffix.lower() in _EXCLUDED_SUFFIXES:
        return True
    if len(rel.parts) >= 2 and rel.parts[0] == "data" and rel.parts[1] == "uploads":
        return True
    return False


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _get_source_commit_sha() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def package_release(version: str = APP_VERSION) -> dict[str, object]:
    dist_dir = PROJECT_ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dist_dir / f"NIYAM-v{version}.zip"
    sha_path = dist_dir / f"NIYAM-v{version}.sha256"
    manifest_path = dist_dir / "RELEASE_MANIFEST.json"

    files_to_pack: list[tuple[Path, str]] = []
    for fname in _INCLUDED_TOP_FILES:
        fp = PROJECT_ROOT / fname
        if fp.is_file():
            files_to_pack.append((fp, fname))

    for dir_rel in _INCLUDED_DIRS:
        base = PROJECT_ROOT / dir_rel
        if not base.exists():
            continue
        for item in sorted(base.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(PROJECT_ROOT)
            if _should_exclude(rel):
                continue
            files_to_pack.append((item, str(rel).replace("\\", "/")))

    file_entries: list[dict[str, object]] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for src_path, arc_rel in files_to_pack:
            zf.write(src_path, arcname=f"NIYAM-v{version}/{arc_rel}")
            file_entries.append(
                {
                    "path": arc_rel,
                    "bytes": src_path.stat().st_size,
                    "sha256": _sha256_file(src_path),
                }
            )

    zip_sha = _sha256_file(zip_path)
    sha_path.write_text(f"{zip_sha}  {zip_path.name}\n", encoding="utf-8")

    build_ts = datetime.now(timezone.utc).isoformat()
    commit_sha = _get_source_commit_sha()
    manifest = {
        "product": "NIYAM",
        "release_version": version,
        "build_timestamp": build_ts,
        "source_commit_sha": commit_sha,
        "archive_name": zip_path.name,
        "archive_sha256": zip_sha,
        "archive_bytes": zip_path.stat().st_size,
        "file_count": len(file_entries),
        "excluded_sensitive_paths": [
            ".env",
            "storage/",
            "data/uploads/",
            ".venv/",
            "node_modules/",
            "dist/",
            ".output/",
            "*.db",
        ],
        "file_manifest": file_entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    ver = sys.argv[1] if len(sys.argv) > 1 else APP_VERSION
    info = package_release(ver)
    print(
        json.dumps(
            {
                "release_version": info["release_version"],
                "source_commit_sha": info["source_commit_sha"],
                "archive_name": info["archive_name"],
                "archive_sha256": info["archive_sha256"],
                "archive_bytes": info["archive_bytes"],
                "file_count": info["file_count"],
            },
            indent=2,
        )
    )
