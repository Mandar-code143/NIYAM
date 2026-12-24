from __future__ import annotations

from contextlib import asynccontextmanager
import logging
import os
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    auth,
    documents,
    evaluation,
    health,
    ingestion,
    matters,
    research,
    retrieval,
    settings_and_usage,
    threads,
)
from app.config import get_settings
from app.database.database import init_database

logger = logging.getLogger("niyam.api")
_API_KEY_PATTERN = re.compile(r"(?:AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9_\-]{16,})")


class _SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = redact_secret_text(msg)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def redact_secret_text(text_val: str) -> str:
    redacted = _API_KEY_PATTERN.sub("[REDACTED_API_KEY]", text_val)
    for env_name in ("GEMINI_API_KEY", "LLM_API_KEY"):
        active_key = os.getenv(env_name, "").strip()
        if active_key and len(active_key) >= 8:
            redacted = redacted.replace(active_key, "[REDACTED_API_KEY]")
    return redacted


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    niyam_logger = logging.getLogger("niyam")
    if not any(isinstance(f, _SecretRedactionFilter) for f in niyam_logger.filters):
        niyam_logger.addFilter(_SecretRedactionFilter())

    application = FastAPI(
        title="NIYAM Statutory Legal Research API",
        description="Cited legal research assistant for Indian IT and Data Protection Law.",
        version=settings.app_version,
        lifespan=lifespan,
    )

    origin_regex = (
        r"^http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+):(3000|5173|4173)$"
        if settings.enable_lan_cors
        else r"^http://(localhost|127\.0\.0\.1):(3000|5173|4173)$"
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_origin_regex=origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    )

    @application.middleware("http")
    async def limit_request_body_size(request: Request, call_next):
        is_upload = request.url.path == "/api/documents/upload"
        max_bytes = settings.max_upload_bytes if is_upload else settings.max_request_body_bytes
        content_len = request.headers.get("content-length")
        if content_len:
            try:
                if int(content_len) > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={
                            "error": {
                                "code": "request_too_large",
                                "message": f"Request payload exceeds {max_bytes} byte limit.",
                            }
                        },
                    )
            except ValueError:
                pass
        if request.method in {"POST", "PUT", "PATCH"} and not is_upload:
            body = await request.body()
            if len(body) > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "request_too_large",
                            "message": f"Request payload exceeds {max_bytes} byte limit.",
                        }
                    },
                )
        return await call_next(request)

    @application.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
            payload = {"error": exc.detail}
        else:
            payload = {
                "error": {
                    "code": f"http_{exc.status_code}",
                    "message": str(exc.detail) if exc.detail else "Request failed",
                }
            }
        return JSONResponse(status_code=exc.status_code, content=payload)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Invalid request parameters",
                    "details": {"errors": exc.errors()},
                }
            },
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled backend error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected internal error occurred. Check backend logs for details.",
                }
            },
        )

    application.include_router(health.router, prefix="/api")
    application.include_router(auth.router, prefix="/api")
    application.include_router(matters.router, prefix="/api")
    application.include_router(documents.router, prefix="/api")
    application.include_router(research.router, prefix="/api")
    application.include_router(ingestion.router, prefix="/api")
    application.include_router(retrieval.router, prefix="/api")
    application.include_router(threads.router, prefix="/api")
    application.include_router(evaluation.router, prefix="/api")
    application.include_router(settings_and_usage.router, prefix="/api")

    return application


app = create_app()
