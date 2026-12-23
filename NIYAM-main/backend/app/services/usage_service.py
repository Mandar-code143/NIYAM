from __future__ import annotations

import math
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models import LlmUsageLog, Matter, MatterMember, User, utc_now


def classify_error_category(error_text: str | None) -> str | None:
    if not error_text:
        return None
    low = error_text.lower()
    if "not configured" in low or "unset" in low or "missing credentials" in low:
        return "not_configured"
    if "429" in low or "rate limit" in low or "quota" in low:
        return "rate_limit"
    if "timeout" in low or "timed out" in low:
        return "timeout"
    if "503" in low or "unavailable" in low or "connection" in low or "getaddrinfo" in low:
        return "endpoint_unavailable"
    if "pydantic" in low or "schema" in low or "json" in low:
        return "malformed_response"
    return "provider_error"


def record_llm_usage(
    session: Session,
    *,
    user_id: str | None,
    matter_id: str | None,
    answer_id: str | None,
    provider: str,
    model_name: str,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None,
    retrieval_latency_ms: float,
    generation_latency_ms: float,
    total_latency_ms: float,
    success: bool,
    error_category: str | None = None,
) -> LlmUsageLog:
    row = LlmUsageLog(
        id=str(uuid.uuid4()),
        user_id=user_id,
        matter_id=matter_id,
        answer_id=answer_id,
        provider=provider[:48],
        model_name=model_name[:160],
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        retrieval_latency_ms=round(float(retrieval_latency_ms), 2),
        generation_latency_ms=round(float(generation_latency_ms), 2),
        total_latency_ms=round(float(total_latency_ms), 2),
        success=success,
        error_category=(error_category[:64] if error_category else None),
        created_at=utc_now(),
    )
    session.add(row)
    return row


def _percentile(sorted_vals: list[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    idx = max(0, min(len(sorted_vals) - 1, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


def get_usage_summary(
    session: Session,
    *,
    current_user: User,
    matter_id: str | None = None,
    user_id: str | None = None,
    limit: int = 50,
) -> dict[str, object]:
    stmt = select(LlmUsageLog)
    if current_user.role != "administrator":
        accessible_matters = select(Matter.id).where(
            or_(
                Matter.owner_user_id == current_user.id,
                Matter.id.in_(
                    select(MatterMember.matter_id).where(MatterMember.user_id == current_user.id)
                ),
            )
        )
        stmt = stmt.where(
            or_(
                LlmUsageLog.user_id == current_user.id,
                LlmUsageLog.matter_id.in_(accessible_matters),
            )
        )
    elif user_id:
        stmt = stmt.where(LlmUsageLog.user_id == user_id)

    if matter_id:
        stmt = stmt.where(LlmUsageLog.matter_id == matter_id)

    rows = list(session.scalars(stmt.order_by(LlmUsageLog.created_at.desc())).all())
    total_requests = len(rows)
    successful = sum(1 for r in rows if r.success)
    failed = total_requests - successful

    known_prompt = [r.prompt_tokens for r in rows if r.prompt_tokens is not None]
    known_completion = [r.completion_tokens for r in rows if r.completion_tokens is not None]
    known_total = [r.total_tokens for r in rows if r.total_tokens is not None]
    requests_with_tokens = sum(
        1
        for r in rows
        if r.prompt_tokens is not None or r.completion_tokens is not None or r.total_tokens is not None
    )

    gen_latencies = sorted(float(r.generation_latency_ms) for r in rows if r.generation_latency_ms > 0)
    tot_latencies = sorted(float(r.total_latency_ms) for r in rows if r.total_latency_ms > 0)

    by_model: dict[str, dict[str, object]] = {}
    for r in rows:
        key = f"{r.provider}:{r.model_name}"
        bucket = by_model.setdefault(
            key,
            {
                "provider": r.provider,
                "model_name": r.model_name,
                "requests": 0,
                "successful": 0,
                "failed": 0,
                "known_total_tokens": 0,
                "requests_with_tokens": 0,
            },
        )
        bucket["requests"] = int(bucket["requests"]) + 1
        if r.success:
            bucket["successful"] = int(bucket["successful"]) + 1
        else:
            bucket["failed"] = int(bucket["failed"]) + 1
        if r.total_tokens is not None:
            bucket["known_total_tokens"] = int(bucket["known_total_tokens"]) + int(r.total_tokens)
            bucket["requests_with_tokens"] = int(bucket["requests_with_tokens"]) + 1

    recent_logs = [
        {
            "id": r.id,
            "user_id": r.user_id,
            "matter_id": r.matter_id,
            "answer_id": r.answer_id,
            "provider": r.provider,
            "model_name": r.model_name,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "total_tokens": r.total_tokens,
            "retrieval_latency_ms": r.retrieval_latency_ms,
            "generation_latency_ms": r.generation_latency_ms,
            "total_latency_ms": r.total_latency_ms,
            "success": r.success,
            "error_category": r.error_category,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows[:limit]
    ]

    return {
        "total_requests": total_requests,
        "successful_requests": successful,
        "failed_requests": failed,
        "requests_with_usage_metadata": requests_with_tokens,
        "requests_without_usage_metadata": total_requests - requests_with_tokens,
        "known_prompt_tokens": sum(known_prompt) if known_prompt else None,
        "known_completion_tokens": sum(known_completion) if known_completion else None,
        "known_total_tokens": sum(known_total) if known_total else None,
        "avg_generation_latency_ms": round(sum(gen_latencies) / len(gen_latencies), 2) if gen_latencies else None,
        "p50_generation_latency_ms": _percentile(gen_latencies, 50),
        "p95_generation_latency_ms": _percentile(gen_latencies, 95),
        "avg_total_latency_ms": round(sum(tot_latencies) / len(tot_latencies), 2) if tot_latencies else None,
        "p95_total_latency_ms": _percentile(tot_latencies, 95),
        "provider_breakdown": list(by_model.values()),
        "logs": recent_logs,
    }
