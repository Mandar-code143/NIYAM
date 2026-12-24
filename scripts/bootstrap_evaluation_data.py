from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import tempfile
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Immutable pinned evaluation dataset revision (NOT a mutable main/master branch URL)
EVAL_DATASET_SOURCE_REVISION = "b629b1c960806cc6ddc1d583634b3cfa19dff571"
EVAL_DATASET_URL = (
    f"https://raw.githubusercontent.com/Mandar-code143/Niyam-1/"
    f"{EVAL_DATASET_SOURCE_REVISION}/backend/tests/fixtures/day3_legal_evaluation_40.json"
)
EVAL_DATASET_EXPECTED_SHA256 = "5dee35f1a66ece1b9e3f619ff86f55c28ac8c0c48d2b5e6f981aee950913f869"
EVAL_DATASET_FILENAME = "day3_legal_evaluation_40.json"
MAX_DATASET_BYTES = 2 * 1024 * 1024  # 2 MB upper bound
ALLOWED_DATASET_HOSTS = frozenset({"raw.githubusercontent.com"})

EXPECTED_TOTAL_CASES = 40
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


@dataclass
class EvaluationDatasetBootstrapResult:
    status: str  # "present_valid" | "downloaded" | "missing" | "invalid" | "failed"
    path: str
    source_revision: str
    source_url: str
    expected_sha256: str
    actual_sha256: str | None = None
    dataset_id: str | None = None
    dataset_version: str | None = None
    total_cases: int = 0
    error: str | None = None
    recovery: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def default_runtime_eval_path(project_root: Path = PROJECT_ROOT) -> Path:
    return (project_root / "storage" / "evaluation" / EVAL_DATASET_FILENAME).resolve()


def _build_ssl_context() -> ssl.SSLContext:
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        try:
            import certifi

            return ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            return ssl.create_default_context()


def _validate_public_https_host(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"Evaluation dataset URL must use HTTPS (got scheme '{parsed.scheme or 'none'}').")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_DATASET_HOSTS:
        raise ValueError(f"Refusing evaluation dataset host '{host or 'unknown'}'; only {sorted(ALLOWED_DATASET_HOSTS)} allowed.")
    try:
        ipaddress.ip_address(host)
        raise ValueError("IP literals are not permitted for evaluation dataset downloads.")
    except ValueError as exc:
        if "IP literals" in str(exc):
            raise
    return host


def _assert_public_dns(hostname: str) -> None:
    try:
        addr_infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"DNS lookup failed for '{hostname}': {exc}") from exc
    for info in addr_infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"Blocked non-public IP address ({ip_str}) resolved for '{hostname}'.")


class _PinnedDatasetRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = _validate_public_https_host(newurl)
        _assert_public_dns(host)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_dataset_bytes(
    raw_bytes: bytes,
    *,
    expected_sha256: str | None = EVAL_DATASET_EXPECTED_SHA256,
) -> tuple[dict[str, object], str]:
    if not raw_bytes:
        raise ValueError("Evaluation dataset file is empty.")
    if len(raw_bytes) > MAX_DATASET_BYTES:
        raise ValueError(f"Evaluation dataset exceeds {MAX_DATASET_BYTES} byte limit ({len(raw_bytes)} bytes).")

    actual_sha = sha256_bytes(raw_bytes)
    if expected_sha256 and actual_sha.lower() != expected_sha256.lower():
        raise ValueError(
            f"SHA-256 mismatch for evaluation dataset: expected {expected_sha256}, got {actual_sha}."
        )

    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Evaluation dataset is not valid UTF-8 JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Evaluation dataset root must be a JSON object.")

    cases = payload.get("cases")
    if not isinstance(cases, list):
        raise ValueError("Evaluation dataset JSON must contain a 'cases' array.")
    if payload.get("total_questions") != EXPECTED_TOTAL_CASES or len(cases) != EXPECTED_TOTAL_CASES:
        raise ValueError(
            f"Expected exactly {EXPECTED_TOTAL_CASES} cases "
            f"(header={payload.get('total_questions')}, actual={len(cases)})."
        )

    seen_ids: set[str] = set()
    seen_questions: set[str] = set()
    cat_counts: Counter[str] = Counter()

    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"Case #{idx} must be a JSON object.")
        cid = str(case.get("id", "")).strip()
        if not cid:
            raise ValueError(f"Case #{idx} is missing an 'id'.")
        if cid in seen_ids:
            raise ValueError(f"Duplicate case id '{cid}'.")
        seen_ids.add(cid)

        q_raw = str(case.get("question", "")).strip()
        q_norm = " ".join(q_raw.lower().split())
        if not q_norm:
            raise ValueError(f"{cid}: missing question text.")
        if q_norm in seen_questions:
            raise ValueError(f"{cid}: duplicate question text.")
        seen_questions.add(q_norm)

        category = case.get("category")
        if category not in EXPECTED_CATEGORY_COUNTS:
            raise ValueError(f"{cid}: invalid category '{category}'.")
        cat_counts[str(category)] += 1

        difficulty = case.get("difficulty")
        if difficulty not in ALLOWED_DIFFICULTIES:
            raise ValueError(f"{cid}: invalid difficulty '{difficulty}'.")

        answerable = case.get("expected_answerable")
        refusal_reason = case.get("expected_refusal_reason")
        primary = case.get("expected_primary_section_ids") or []
        secondary = case.get("accepted_secondary_section_ids") or []
        if not isinstance(primary, list) or not isinstance(secondary, list):
            raise ValueError(f"{cid}: expected section ID lists must be arrays.")

        if answerable is True:
            if refusal_reason is not None:
                raise ValueError(f"{cid}: answerable case cannot specify expected_refusal_reason.")
            if not primary:
                raise ValueError(f"{cid}: answerable case must specify expected_primary_section_ids.")
        elif answerable is False:
            if refusal_reason not in ALLOWED_REFUSAL_REASONS:
                raise ValueError(f"{cid}: refusal case has invalid expected_refusal_reason '{refusal_reason}'.")
            if primary or secondary:
                raise ValueError(f"{cid}: refusal case must not specify primary/secondary section IDs.")
        else:
            raise ValueError(f"{cid}: expected_answerable must be boolean.")

    if dict(cat_counts) != EXPECTED_CATEGORY_COUNTS:
        raise ValueError(
            f"Category distribution mismatch: expected {EXPECTED_CATEGORY_COUNTS}, got {dict(cat_counts)}."
        )

    return payload, actual_sha


def _download_dataset_bytes(url: str) -> bytes:
    host = _validate_public_https_host(url)
    _assert_public_dns(host)

    opener = build_opener(_PinnedDatasetRedirectHandler, HTTPSHandler(context=_build_ssl_context()))
    req = Request(
        url,
        headers={
            "User-Agent": "NIYAM-evaluation-bootstrap/1.0.1",
            "Accept": "application/json,text/plain;q=0.9,*/*;q=0.5",
        },
    )
    with opener.open(req, timeout=30) as response:
        final_host = _validate_public_https_host(response.geturl())
        _assert_public_dns(final_host)
        status = getattr(response, "status", 200)
        if status != 200:
            raise ValueError(f"Unexpected HTTP status {status} downloading evaluation dataset.")
        buf = bytearray()
        while chunk := response.read(64 * 1024):
            buf.extend(chunk)
            if len(buf) > MAX_DATASET_BYTES:
                raise ValueError(f"Evaluation dataset download exceeded {MAX_DATASET_BYTES} bytes.")
        return bytes(buf)


def bootstrap_evaluation_dataset(
    *,
    target_path: Path | None = None,
    project_root: Path = PROJECT_ROOT,
    source_url: str = EVAL_DATASET_URL,
    expected_sha256: str = EVAL_DATASET_EXPECTED_SHA256,
    allow_download: bool = True,
    check_only: bool = False,
    force: bool = False,
) -> EvaluationDatasetBootstrapResult:
    dest = (target_path or default_runtime_eval_path(project_root)).resolve()
    recovery_cmd = (
        f"Run '.\\.venv\\Scripts\\python.exe scripts\\bootstrap_evaluation_data.py' "
        f"(or place the verified dataset with SHA-256 {expected_sha256} at '{dest}')."
    )

    if dest.is_file() and not force:
        try:
            payload, actual_sha = validate_dataset_bytes(
                dest.read_bytes(),
                expected_sha256=expected_sha256,
            )
            return EvaluationDatasetBootstrapResult(
                status="present_valid",
                path=str(dest),
                source_revision=EVAL_DATASET_SOURCE_REVISION,
                source_url=source_url,
                expected_sha256=expected_sha256,
                actual_sha256=actual_sha,
                dataset_id=str(payload.get("dataset_id", "")),
                dataset_version=str(payload.get("dataset_version", "")),
                total_cases=len(payload.get("cases", [])),  # type: ignore[arg-type]
            )
        except (OSError, ValueError) as exc:
            if check_only or not allow_download:
                return EvaluationDatasetBootstrapResult(
                    status="invalid",
                    path=str(dest),
                    source_revision=EVAL_DATASET_SOURCE_REVISION,
                    source_url=source_url,
                    expected_sha256=expected_sha256,
                    error=f"Existing runtime evaluation dataset is invalid: {exc}",
                    recovery=recovery_cmd,
                )

    if check_only or not allow_download:
        return EvaluationDatasetBootstrapResult(
            status="missing",
            path=str(dest),
            source_revision=EVAL_DATASET_SOURCE_REVISION,
            source_url=source_url,
            expected_sha256=expected_sha256,
            error=f"Runtime evaluation dataset not found at '{dest}'.",
            recovery=recovery_cmd,
        )

    tmp_path: Path | None = None
    try:
        raw_bytes = _download_dataset_bytes(source_url)
        payload, actual_sha = validate_dataset_bytes(raw_bytes, expected_sha256=expected_sha256)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".eval_ds.", suffix=".tmp", dir=dest.parent)
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw_bytes)
            fh.flush()
            os.fsync(fh.fileno())
        tmp_path.replace(dest)
        tmp_path = None
        return EvaluationDatasetBootstrapResult(
            status="downloaded",
            path=str(dest),
            source_revision=EVAL_DATASET_SOURCE_REVISION,
            source_url=source_url,
            expected_sha256=expected_sha256,
            actual_sha256=actual_sha,
            dataset_id=str(payload.get("dataset_id", "")),
            dataset_version=str(payload.get("dataset_version", "")),
            total_cases=len(payload.get("cases", [])),  # type: ignore[arg-type]
        )
    except (OSError, URLError, ValueError, RuntimeError) as exc:
        return EvaluationDatasetBootstrapResult(
            status="failed",
            path=str(dest),
            source_revision=EVAL_DATASET_SOURCE_REVISION,
            source_url=source_url,
            expected_sha256=expected_sha256,
            error=f"Failed to download/verify evaluation dataset: {exc}",
            recovery=recovery_cmd,
        )
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision and SHA-256 verify the NIYAM 40-question runtime evaluation dataset."
    )
    parser.add_argument("--target", type=Path, default=None, help="Override runtime destination path.")
    parser.add_argument("--check-only", action="store_true", help="Verify existing file without downloading.")
    parser.add_argument("--skip-download", action="store_true", help="Do not download if missing.")
    parser.add_argument("--force", action="store_true", help="Re-download even if a valid file exists.")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    args = parser.parse_args()

    result = bootstrap_evaluation_dataset(
        target_path=args.target,
        allow_download=not args.skip_download,
        check_only=args.check_only,
        force=args.force,
    )
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(f"Evaluation Dataset Status : {result.status.upper()}")
        print(f"Runtime Path              : {result.path}")
        print(f"Pinned Source Revision    : {result.source_revision}")
        print(f"Expected SHA-256          : {result.expected_sha256}")
        if result.actual_sha256:
            print(f"Verified SHA-256          : {result.actual_sha256}")
            print(f"Dataset                   : {result.dataset_id} v{result.dataset_version} ({result.total_cases} cases)")
        if result.error:
            print(f"Error                     : {result.error}", file=sys.stderr)
        if result.recovery:
            print(f"Recovery                  : {result.recovery}", file=sys.stderr)

    return 0 if result.status in {"present_valid", "downloaded"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
