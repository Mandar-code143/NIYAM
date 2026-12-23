# NIYAM — Day 5 Usage & Latency Observability Audit

**Audit Timestamp:** 2026-12-22T20:15:00+05:30  
**Scope:** Persistent Token Usage, Mean/Percentile Latency, Error Classification, Access Control, `/settings` UI

---

## 1. Tracked Telemetry Schema & Honest Token Accounting

- **ORM Model & Migration:** `LlmUsageLog` (`backend/app/database/models.py`, migration `0007_llm_usage_logs`).
- **Fields Captured per Research Request:** `user_id`, `matter_id`, `answer_id`, `provider`, `model_name`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `retrieval_latency_ms`, `generation_latency_ms`, `total_latency_ms`, `success`, `error_category`, `created_at`.
- **No Fabricated Counts:** When an endpoint or local OpenAI-compatible runtime omits `usage` metadata, NIYAM persists `null` (`None` in SQLite) and displays `Unavailable` / `null` rather than `0`, tracking `requests_with_usage_metadata` vs `requests_without_usage_metadata`.
- **Safe Error Classification:** `classify_error_category()` records redacted categories (`not_configured`, `rate_limit`, `timeout`, `endpoint_unavailable`, `malformed_response`, `provider_error`) without logging raw exceptions containing API keys.

---

## 2. UI Metrics & Authorization Verification

- **Route `/settings` (`src/routes/settings.tsx`):**
  - Displays Total Requests, Success / Failed counts, Known Tokens (with metadata coverage), Avg / P50 / P95 Generation Latency, **Provider / Model Breakdown table**, and recent log rows.
  - Exposes a **Matter Filter** across accessible matters (`GET /api/matters`) and an **Administrator User Filter** (`GET /api/admin/users`) when signed in as an Administrator.
- **Access Control:** `get_usage_summary()` restricts Associate callers to logs where `LlmUsageLog.user_id == current_user.id` or `LlmUsageLog.matter_id` belongs to a matter they own/join. Verified in `backend/tests/test_llm_providers_and_usage.py`.
