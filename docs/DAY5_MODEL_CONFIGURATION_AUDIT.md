# NIYAM — Day 5 Model Configuration & Observability Audit

**Audit Timestamp:** 2026-12-22T20:14:00+05:30  
**Scope:** Multi-Provider LLM Settings (`Part C`), Persistent Usage & Latency Logging (`Part D`)

---

## 1. Multi-Provider LLM Abstraction (`backend/app/services/generation/llm_provider.py`)

| Setting               | Purpose                                                                                 | Backward Compatibility & Security                                                                           |
| :-------------------- | :-------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------- |
| `LLM_PROVIDER`        | Selects `gemini` (default), `openai_compatible`, or `local_openai`                      | Defaults cleanly to `gemini` with `GEMINI_API_KEY` and `GEMINI_MODEL`                                       |
| `LLM_BASE_URL`        | Endpoint URL for `openai_compatible` or `local_openai` (e.g. Ollama/vLLM OpenAI bridge) | Validated for `http://` or `https://` scheme + non-empty `netloc`                                           |
| `LLM_API_KEY`         | Provider credential (falls back to `GEMINI_API_KEY` when `LLM_PROVIDER=gemini`)         | Never serialized raw to browser; `/api/settings/llm` exposes only `masked_api_key` (`AIza...1234` / `****`) |
| `LLM_MODEL`           | Model identifier (falls back to `GEMINI_MODEL` for Gemini)                              | Required when `openai_compatible` / `local_openai` is active                                                |
| `LLM_TIMEOUT_SECONDS` | Request timeout bounds (`1..300` seconds)                                               | Validated at startup/settings check cleanly                                                                 |

All providers share the exact same `SYSTEM_INSTRUCTIONS`, `build_evidence_prompt()`, Pydantic `GeminiAnswerPayload` schema validation, `verify_citations()`, and `verify_claims_support()` pipeline. Transient `429`/`503` API errors use controlled exponential backoff (`15s`/`30s` on free-tier `429` when timeout allows; `1.5s`/`3s` on `503`).

**Test Verification (`backend/tests/test_llm_providers_and_usage.py`):**

- Valid Gemini, missing credentials (`not_configured`), invalid provider/timeout/missing base URL, and API key masking tested cleanly.
- `openai_compatible` end-to-end research generation tested with mocked OpenAI SDK client, verifying token persistence (`prompt_tokens`, `completion_tokens`, `total_tokens`), citation verification, and honest `null` token persistence when a provider omits `usage`.

---

## 2. Usage & Latency Observability (`backend/app/services/usage_service.py`, `/settings`)

- **Database Schema (`0007_llm_usage_logs` -> `llm_usage_logs`):** Persists `user_id`, `matter_id`, `answer_id`, `provider`, `model_name`, `prompt_tokens`, `completion_tokens`, `total_tokens` (nullable — never fabricated as `0`), `retrieval_latency_ms`, `generation_latency_ms`, `total_latency_ms`, `success`, `error_category` (`not_configured`, `rate_limit`, `timeout`, `endpoint_unavailable`, `malformed_response`, `provider_error`), and `created_at`.
- **Aggregates & Access Control (`GET /api/usage`):** Returns `total_requests`, `successful_requests`, `failed_requests`, `requests_with_usage_metadata`, `requests_without_usage_metadata`, known token sums (`null` when none reported), mean/p50/p95 generation latency, average/p95 total latency, `provider_breakdown`, and recent log entries. Associates see strictly their own and authorized-matter logs; Administrators can filter across users and matters on `/settings`.
