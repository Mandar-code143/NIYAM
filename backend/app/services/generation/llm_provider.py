from __future__ import annotations

from dataclasses import dataclass
import json
import time
from typing import Any
from urllib.parse import urlparse

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
import openai
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.services.generation.gemini_service import (
    SYSTEM_INSTRUCTIONS,
    GeminiAnswerPayload,
    GeminiGenerationError,
    GeminiNotConfiguredError,
    _strip_json_fences,
    build_evidence_prompt,
)
from app.services.retrieval.basic_retriever import RetrievedPassage

SUPPORTED_PROVIDERS = ("gemini", "openai_compatible", "local_openai")


@dataclass(frozen=True)
class LlmProviderConfigStatus:
    provider: str
    model: str
    base_url: str | None
    timeout_seconds: float
    configured: bool
    masked_api_key: str | None
    config_valid: bool
    config_error: str | None


@dataclass(frozen=True)
class LlmGenerationMetadata:
    provider: str
    model_name: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    latency_ms: float


def mask_api_key(key: str | None) -> str | None:
    if not key or not key.strip():
        return None
    cleaned = key.strip()
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def validate_llm_configuration(settings: Settings | None = None) -> LlmProviderConfigStatus:
    cfg = settings or get_settings()
    provider = (cfg.llm_provider or "gemini").strip().lower()
    model = (cfg.llm_model or "").strip()
    api_key = (cfg.llm_api_key or (cfg.gemini_api_key if provider == "gemini" else None) or "").strip() or None
    base_url = (cfg.llm_base_url or "").strip() or None

    if provider not in SUPPORTED_PROVIDERS:
        return LlmProviderConfigStatus(
            provider=provider,
            model=model,
            base_url=base_url,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=False,
            masked_api_key=mask_api_key(api_key),
            config_valid=False,
            config_error=f"Unsupported LLM_PROVIDER '{provider}'. Choose one of: {', '.join(SUPPORTED_PROVIDERS)}.",
        )

    if cfg.llm_timeout_seconds <= 0 or cfg.llm_timeout_seconds > 300:
        return LlmProviderConfigStatus(
            provider=provider,
            model=model,
            base_url=base_url,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=False,
            masked_api_key=mask_api_key(api_key),
            config_valid=False,
            config_error="LLM_TIMEOUT_SECONDS must be between 1 and 300 seconds.",
        )

    if provider == "gemini":
        effective_model = model or cfg.gemini_model
        if not api_key:
            return LlmProviderConfigStatus(
                provider=provider,
                model=effective_model,
                base_url=base_url,
                timeout_seconds=cfg.llm_timeout_seconds,
                configured=False,
                masked_api_key=None,
                config_valid=True,
                config_error="GEMINI_API_KEY / LLM_API_KEY is unset. Generation is disabled until configured.",
            )
        return LlmProviderConfigStatus(
            provider=provider,
            model=effective_model,
            base_url=None,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=True,
            masked_api_key=mask_api_key(api_key),
            config_valid=True,
            config_error=None,
        )

    # openai_compatible or local_openai
    if not base_url:
        return LlmProviderConfigStatus(
            provider=provider,
            model=model,
            base_url=None,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=False,
            masked_api_key=mask_api_key(api_key),
            config_valid=False,
            config_error=f"LLM_BASE_URL is required when LLM_PROVIDER='{provider}'.",
        )
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return LlmProviderConfigStatus(
            provider=provider,
            model=model,
            base_url=base_url,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=False,
            masked_api_key=mask_api_key(api_key),
            config_valid=False,
            config_error="LLM_BASE_URL must be a valid http:// or https:// endpoint URL.",
        )
    if not model:
        return LlmProviderConfigStatus(
            provider=provider,
            model="",
            base_url=base_url,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=False,
            masked_api_key=mask_api_key(api_key),
            config_valid=False,
            config_error=f"LLM_MODEL is required when LLM_PROVIDER='{provider}'.",
        )
    if provider == "openai_compatible" and not api_key:
        return LlmProviderConfigStatus(
            provider=provider,
            model=model,
            base_url=base_url,
            timeout_seconds=cfg.llm_timeout_seconds,
            configured=False,
            masked_api_key=None,
            config_valid=True,
            config_error="LLM_API_KEY is unset for openai_compatible provider.",
        )

    return LlmProviderConfigStatus(
        provider=provider,
        model=model,
        base_url=base_url,
        timeout_seconds=cfg.llm_timeout_seconds,
        configured=True,
        masked_api_key=mask_api_key(api_key),
        config_valid=True,
        config_error=None,
    )


def _extract_gemini_usage(response: Any) -> tuple[int | None, int | None, int | None]:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return None, None, None
    prompt_t = getattr(meta, "prompt_token_count", None)
    comp_t = getattr(meta, "candidates_token_count", None)
    total_t = getattr(meta, "total_token_count", None)
    return (
        int(prompt_t) if isinstance(prompt_t, int) else None,
        int(comp_t) if isinstance(comp_t, int) else None,
        int(total_t) if isinstance(total_t, int) else None,
    )


def _extract_openai_usage(response: Any) -> tuple[int | None, int | None, int | None]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None, None, None
    prompt_t = getattr(usage, "prompt_tokens", None)
    comp_t = getattr(usage, "completion_tokens", None)
    total_t = getattr(usage, "total_tokens", None)
    return (
        int(prompt_t) if isinstance(prompt_t, int) else None,
        int(comp_t) if isinstance(comp_t, int) else None,
        int(total_t) if isinstance(total_t, int) else None,
    )


class ConfiguredLlmService:
    """Unified provider abstraction preserving Gemini while supporting OpenAI-compatible/local endpoints."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def generate_answer(
        self,
        question: str,
        passages: list[RetrievedPassage],
    ) -> tuple[GeminiAnswerPayload, str]:
        payload, meta = self.generate_answer_with_usage(question, passages)
        return payload, meta.model_name

    def generate_answer_with_usage(
        self,
        question: str,
        passages: list[RetrievedPassage],
    ) -> tuple[GeminiAnswerPayload, LlmGenerationMetadata]:
        status = validate_llm_configuration(self.settings)
        if not status.config_valid:
            raise GeminiGenerationError(status.config_error or "Invalid LLM provider configuration.")
        if not status.configured:
            raise GeminiNotConfiguredError(
                status.config_error or "Configured LLM provider is missing credentials or endpoint settings."
            )
        if not passages:
            raise GeminiGenerationError("Cannot invoke LLM generation without retrieved evidence passages.")

        if status.provider == "gemini":
            return self._call_gemini(question, passages, status)
        return self._call_openai_compatible(question, passages, status)

    def _call_gemini(
        self,
        question: str,
        passages: list[RetrievedPassage],
        status: LlmProviderConfigStatus,
    ) -> tuple[GeminiAnswerPayload, LlmGenerationMetadata]:
        api_key = self.settings.llm_api_key or self.settings.gemini_api_key
        model_name = status.model
        prompt = build_evidence_prompt(question, passages)
        client = genai.Client(api_key=api_key)

        t0 = time.perf_counter()
        response = None
        last_api_error: genai_errors.APIError | None = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTIONS,
                        temperature=0.1,
                        max_output_tokens=2048,
                        response_mime_type="application/json",
                        response_schema=GeminiAnswerPayload,
                    ),
                )
                break
            except genai_errors.APIError as exc:
                last_api_error = exc
                status_code = getattr(exc, "code", None)
                if status_code in {429, 503} and attempt < 2:
                    if status_code == 429 and self.settings.llm_timeout_seconds >= 20:
                        time.sleep(15.0 * (attempt + 1))
                    else:
                        time.sleep(1.5 * (2**attempt))
                    continue
                raise GeminiGenerationError(
                    f"Gemini model '{model_name}' failed ({exc}). Verify GEMINI_API_KEY/LLM_API_KEY and model settings."
                ) from exc
            except Exception as exc:
                raise GeminiGenerationError(f"Unexpected Gemini SDK failure for model '{model_name}': {exc}") from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if response is None and last_api_error is not None:
            raise GeminiGenerationError(f"Gemini model '{model_name}' failed ({last_api_error}).")

        p_tok, c_tok, tot_tok = _extract_gemini_usage(response)
        meta = LlmGenerationMetadata(
            provider="gemini",
            model_name=model_name,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=tot_tok,
            latency_ms=elapsed_ms,
        )

        parsed_obj = getattr(response, "parsed", None)
        if isinstance(parsed_obj, GeminiAnswerPayload):
            return parsed_obj, meta

        raw_text = getattr(response, "text", None) or ""
        if not raw_text.strip():
            raise GeminiGenerationError(f"Gemini model '{model_name}' returned an empty response.")
        try:
            data = json.loads(_strip_json_fences(raw_text))
            return GeminiAnswerPayload.model_validate(data), meta
        except (json.JSONDecodeError, ValidationError) as exc:
            raise GeminiGenerationError(f"Gemini response failed Pydantic schema validation: {exc}") from exc

    def _call_openai_compatible(
        self,
        question: str,
        passages: list[RetrievedPassage],
        status: LlmProviderConfigStatus,
    ) -> tuple[GeminiAnswerPayload, LlmGenerationMetadata]:
        api_key = self.settings.llm_api_key or "local-no-key-required"
        client = openai.OpenAI(
            api_key=api_key,
            base_url=status.base_url,
            timeout=status.timeout_seconds,
        )
        prompt = (
            build_evidence_prompt(question, passages)
            + '\n\nReturn strictly valid JSON with keys: {"answerable": bool, "answer": str, '
            '"claims": [{"text": str, "citation_ids": [str]}], '
            '"citations": [{"section_id": str}], "refusal_reason": str|null}.'
        )

        t0 = time.perf_counter()
        response = None
        for attempt in range(2):
            try:
                response = client.chat.completions.create(
                    model=status.model,
                    messages=[
                        {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"},
                )
                break
            except openai.RateLimitError as exc:
                if attempt == 0:
                    time.sleep(1.0)
                    continue
                raise GeminiGenerationError(f"Provider '{status.provider}' rate limit exceeded: {exc}") from exc
            except openai.APITimeoutError as exc:
                raise GeminiGenerationError(
                    f"Provider '{status.provider}' timed out after {status.timeout_seconds}s."
                ) from exc
            except openai.APIConnectionError as exc:
                raise GeminiGenerationError(
                    f"Provider '{status.provider}' endpoint unavailable ({status.base_url}): {exc}"
                ) from exc
            except openai.APIError as exc:
                raise GeminiGenerationError(f"Provider '{status.provider}' returned an API error: {exc}") from exc
            except Exception as exc:
                raise GeminiGenerationError(f"Unexpected provider failure ({status.provider}): {exc}") from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        p_tok, c_tok, tot_tok = _extract_openai_usage(response)
        meta = LlmGenerationMetadata(
            provider=status.provider,
            model_name=status.model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=tot_tok,
            latency_ms=elapsed_ms,
        )

        choices = getattr(response, "choices", None) or []
        raw_text = ""
        if choices:
            msg = getattr(choices[0], "message", None)
            raw_text = getattr(msg, "content", None) or ""
        if not raw_text.strip():
            raise GeminiGenerationError(f"Provider '{status.provider}' returned an empty response.")

        try:
            data = json.loads(_strip_json_fences(raw_text))
            return GeminiAnswerPayload.model_validate(data), meta
        except (json.JSONDecodeError, ValidationError) as exc:
            raise GeminiGenerationError(
                f"Provider '{status.provider}' response failed Pydantic schema validation: {exc}"
            ) from exc
