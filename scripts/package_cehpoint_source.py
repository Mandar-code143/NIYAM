from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_BASENAME = "NIYAM-CEHPOINT-SOURCE"
ARCHIVE_ROOT = "NIYAM-CEHPOINT-SOURCE"
APP_VERSION = "1.0.4"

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
    "install.sh",
    "start.ps1",
    "start.sh",
    "stop.ps1",
    "uninstall.ps1",
    "Dockerfile",
    ".dockerignore",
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
)

_EXCLUDED_PART_NAMES = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    ".venv",
    "venv",
    "env",
    ".output",
    ".nitro",
    ".tanstack",
    ".wrangler",
    ".git",
    "dist",
    "storage",
    "uploads",
    "reports",
    "data",
    "fixtures",
    ".huggingface",
    ".cache",
}

_EXCLUDED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".log",
    ".db",
    ".db-wal",
    ".db-shm",
    ".db-journal",
    ".sqlite",
    ".sqlite3",
    ".pdf",
    ".csv",
    ".parquet",
    ".feather",
    ".npy",
    ".npz",
    ".pt",
    ".pth",
    ".bin",
    ".safetensors",
    ".onnx",
    ".gguf",
    ".ckpt",
    ".h5",
    ".pkl",
    ".joblib",
    ".zip",
    ".tar",
    ".gz",
    ".7z",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

_REQUIRED_ARCHIVE_FILES = (
    "README.md",
    "CHANGELOG.md",
    ".env.example",
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "vite.config.ts",
    "install.ps1",
    "start.ps1",
    "stop.ps1",
    "backend/requirements.txt",
    "backend/constraints.tested-py310.txt",
    "backend/pytest.ini",
    "backend/app/main.py",
    "backend/app/config.py",
    "backend/app/api/routes/auth.py",
    "backend/app/services/auth/auth_service.py",
    "backend/app/services/evaluation/evaluator.py",
    "backend/app/services/ingestion/source_registry.py",
    "backend/app/services/ingestion/download_service.py",
    "backend/tests/test_demo_mode.py",
    "backend/tests/test_bootstrap_evaluation_data.py",
    "backend/tests/test_release_audit_regressions.py",
    "backend/tests/test_new_legal_sources.py",
    "src/routes/login.tsx",
    "src/routes/setup.tsx",
    "src/routes/evaluation.tsx",
    "src/components/auth/AuthContext.tsx",
    "src/components/layout/AppShell.tsx",
    "src/lib/api.ts",
    "scripts/bootstrap_install.py",
    "scripts/bootstrap_evaluation_data.py",
    "scripts/download_sources.py",
    "scripts/verify_sources.py",
    "scripts/validate_day3_evaluation_set.py",
    "scripts/package_cehpoint_source.py",
)

_SECRET_PATTERNS = (
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}")),
    ("openai_like_key", re.compile(r"sk-[A-Za-z0-9_\-]{20,}")),
    ("github_pat", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
)

# SHA-256 hashes of exact synthetic placeholder strings used solely in unit tests for redaction/masking assertions.
_KNOWN_SYNTHETIC_TEST_HASHES = frozenset(
    {
        "0900a2f3c0142298444a7ac0ec7596c5d0464750a771e261b944d2a746d0f6c5",
        "38a07bb738fd2d2e87b3ba68c093173d5ad9d1789a876c34802b9d3e4d0c0ccd",
    }
)

_TEXT_SCAN_SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".json",
    ".md",
    ".ps1",
    ".bat",
    ".txt",
    ".ini",
    ".toml",
    ".yaml",
    ".yml",
    ".env",
    ".example",
    ".css",
    ".html",
}

_EXCLUDED_TOP_DIRS_COUNT_ONLY = ("data", "reports", "docs", "storage", "node_modules", ".venv", ".output", ".nitro", ".tanstack")


def _should_exclude(rel: Path) -> bool:
    if any(part in _EXCLUDED_PART_NAMES for part in rel.parts):
        return True
    name = rel.name
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return True
    lower_name = name.lower()
    if any(lower_name.endswith(sfx) for sfx in _EXCLUDED_SUFFIXES):
        return True
    # Exclude test fixtures explicitly even if nested elsewhere
    if "tests" in rel.parts and "fixtures" in rel.parts:
        return True
    # Exclude generated evaluation reports or audit data
    if rel.parts and rel.parts[0] in {"reports", "data", "storage"}:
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


def _scan_file_for_secrets(path: Path, rel_str: str) -> list[str]:
    findings: list[str] = []
    if path.suffix.lower() not in _TEXT_SCAN_SUFFIXES and path.name != ".env.example":
        return findings
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return findings
    for label, pattern in _SECRET_PATTERNS:
        for match in pattern.finditer(content):
            match_hash = hashlib.sha256(match.group(0).encode("utf-8")).hexdigest()
            if match_hash in _KNOWN_SYNTHETIC_TEST_HASHES and rel_str.startswith("backend/tests/"):
                continue
            findings.append(f"{rel_str}: matched {label}")
    if path.name == ".env.example":
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            if key.strip() in {"GEMINI_API_KEY", "LLM_API_KEY"} and val.strip():
                findings.append(f"{rel_str}: non-empty {key.strip()} value in .env.example")
    return findings


def _count_files_under(rel_dir: str) -> int:
    target = PROJECT_ROOT / rel_dir
    if not target.exists():
        return 0
    total = 0
    stack = [str(target)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        total += 1
        except OSError:
            pass
    return total


def verify_archive(zip_path: Path) -> dict[str, object]:
    errors: list[str] = []
    prefix = f"{ARCHIVE_ROOT}/"

    with zipfile.ZipFile(zip_path, "r") as zf:
        corrupt = zf.testzip()
        if corrupt is not None:
            errors.append(f"Corrupt ZIP entry detected: {corrupt}")

        names = zf.namelist()
        if len(names) != len(set(names)):
            errors.append("Duplicate file entries detected in ZIP.")
        rel_names: list[str] = []
        top_roots: set[str] = set()
        for entry in names:
            if entry.startswith("/") or entry.startswith("\\") or ".." in Path(entry).parts:
                errors.append(f"Unsafe ZIP path: {entry}")
            if re.match(r"^[A-Za-z]:", entry):
                errors.append(f"Absolute Windows drive path in ZIP: {entry}")
            if "/" in entry:
                top_roots.add(entry.split("/", 1)[0])
            if entry.startswith(prefix):
                rel = entry[len(prefix) :]
            else:
                rel = entry
            rel_names.append(rel)
            rel_path = Path(rel)
            if _should_exclude(rel_path):
                errors.append(f"Prohibited entry present in ZIP: {rel}")

        if top_roots != {ARCHIVE_ROOT}:
            errors.append(f"Expected single root directory '{ARCHIVE_ROOT}', found: {sorted(top_roots)}")

        rel_set = set(rel_names)
        for required in _REQUIRED_ARCHIVE_FILES:
            if required not in rel_set:
                errors.append(f"Missing required file in ZIP: {required}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "checked_entry_count": len(names),
    }


def package_cehpoint_source() -> dict[str, object]:
    dist_dir = PROJECT_ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dist_dir / f"{ARCHIVE_BASENAME}.zip"
    sha_path = dist_dir / f"{ARCHIVE_BASENAME}.sha256"
    manifest_path = dist_dir / f"{ARCHIVE_BASENAME}-MANIFEST.json"

    files_to_pack: list[tuple[Path, str]] = []
    excluded_in_scanned_dirs = 0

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
                excluded_in_scanned_dirs += 1
                continue
            files_to_pack.append((item, str(rel).replace("\\", "/")))

    excluded_dir_counts: dict[str, int] = {}
    for d in _EXCLUDED_TOP_DIRS_COUNT_ONLY:
        cnt = _count_files_under(d)
        if cnt > 0:
            excluded_dir_counts[d] = cnt
    total_excluded_count = excluded_in_scanned_dirs + sum(excluded_dir_counts.values())
    if (PROJECT_ROOT / ".env").is_file():
        total_excluded_count += 1

    secret_findings: list[str] = []
    for src_path, arc_rel in files_to_pack:
        secret_findings.extend(_scan_file_for_secrets(src_path, arc_rel))
    if secret_findings:
        raise RuntimeError(
            "Aborting packaging — potential secrets detected:\n" + "\n".join(secret_findings)
        )

    file_entries: list[dict[str, object]] = []
    uncompressed_bytes = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src_path, arc_rel in files_to_pack:
            size = src_path.stat().st_size
            uncompressed_bytes += size
            zf.write(src_path, arcname=f"{ARCHIVE_ROOT}/{arc_rel}")
            file_entries.append(
                {
                    "path": arc_rel,
                    "bytes": size,
                    "sha256": _sha256_file(src_path),
                }
            )

    verification = verify_archive(zip_path)
    if not verification["valid"]:
        raise RuntimeError(
            "Archive verification failed:\n" + "\n".join(verification["errors"])  # type: ignore[arg-type]
        )

    zip_sha = _sha256_file(zip_path)
    zip_bytes = zip_path.stat().st_size
    sha_path.write_text(f"{zip_sha}  {zip_path.name}\n", encoding="utf-8")

    manifest = {
        "product": "NIYAM",
        "package_type": "cehpoint_source_only",
        "app_version": APP_VERSION,
        "build_timestamp": datetime.now(timezone.utc).isoformat(),
        "source_commit_sha": _get_source_commit_sha(),
        "archive_name": zip_path.name,
        "archive_root": ARCHIVE_ROOT,
        "archive_sha256": zip_sha,
        "archive_bytes": zip_bytes,
        "archive_kb": round(zip_bytes / 1024, 2),
        "uncompressed_bytes": uncompressed_bytes,
        "included_file_count": len(file_entries),
        "excluded_file_count": total_excluded_count,
        "excluded_in_scanned_dirs": excluded_in_scanned_dirs,
        "excluded_top_dir_file_counts": excluded_dir_counts,
        "secret_scan_findings": 0,
        "verification": verification,
        "excluded_categories": [
            "node_modules/",
            ".venv/ and venv/",
            "Python caches (__pycache__/, .pytest_cache/, *.pyc)",
            ".git/",
            ".output/, .nitro/, .tanstack/, dist/",
            "data/ (statutory PDFs, manifests, custom uploads)",
            "backend/tests/fixtures/ (evaluation and benchmark JSON datasets)",
            "reports/ (generated evaluation reports, audit JSON/CSV)",
            "docs/ (project audit reports and historical docs)",
            "storage/ (SQLite databases, WAL/SHM files, ChromaDB vector index, logs)",
            "Model weights and Hugging Face caches",
            ".env and .env.* (except .env.example)",
            "Private keys, certificates, credentials",
        ],
        "file_manifest": file_entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    try:
        info = package_cehpoint_source()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    print(
        json.dumps(
            {
                "archive_name": info["archive_name"],
                "archive_sha256": info["archive_sha256"],
                "archive_bytes": info["archive_bytes"],
                "archive_kb": info["archive_kb"],
                "uncompressed_bytes": info["uncompressed_bytes"],
                "included_file_count": info["included_file_count"],
                "excluded_file_count": info["excluded_file_count"],
                "secret_scan_findings": info["secret_scan_findings"],
                "verification": info["verification"],
            },
            indent=2,
        )
    )
