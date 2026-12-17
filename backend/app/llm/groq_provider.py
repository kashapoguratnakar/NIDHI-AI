"""Groq LLM provider using the official AsyncGroq SDK with dynamic model discovery."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from typing import Any

import groq
from groq import AsyncGroq

from app.core.config import settings
from app.llm.base import LLMError, LLMResponse, LLMStreamChunk, ModelInfo, ToolCallRequest

logger = logging.getLogger(__name__)

_NON_CHAT_MODEL_MARKERS = (
    "whisper",
    "tts",
    "orpheus",
    "guard",
    "safeguard",
)
_SECRET_RE = re.compile(r"(gsk_[A-Za-z0-9_]+|Bearer\s+[A-Za-z0-9._-]+)", re.IGNORECASE)


def _sanitize_error_text(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", text)


def _is_chat_capable(model_id: str) -> bool:
    lowered = model_id.lower()
    return not any(marker in lowered for marker in _NON_CHAT_MODEL_MARKERS)


class GroqLLMProvider:
    """Async Groq client wrapper with error translation and dynamic model resolution."""

    def __init__(
        self,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        client: AsyncGroq | Any | None = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.GROQ_API_KEY).strip()
        self._timeout = timeout_seconds if timeout_seconds is not None else settings.LLM_TIMEOUT_SECONDS
        self._injected_client = client

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key) or self._injected_client is not None

    def _get_client(self) -> AsyncGroq | Any:
        if self._injected_client is not None:
            return self._injected_client
        if not self._api_key:
            raise LLMError(
                code="unconfigured",
                message="GROQ_API_KEY is not configured.",
                status_code=503,
            )
        return AsyncGroq(api_key=self._api_key, timeout=self._timeout)

    def _translate_groq_exception(self, exc: Exception) -> LLMError:
        if isinstance(exc, LLMError):
            return exc
        if isinstance(exc, groq.AuthenticationError):
            return LLMError(
                code="invalid_api_key",
                message="Groq authentication failed. Verify GROQ_API_KEY in .env.",
                status_code=401,
            )
        if isinstance(exc, groq.RateLimitError):
            return LLMError(
                code="rate_limit",
                message="Groq rate limit exceeded. Please retry shortly.",
                status_code=429,
            )
        if isinstance(exc, groq.APITimeoutError):
            return LLMError(
                code="timeout",
                message="Groq API request timed out.",
                status_code=504,
            )
        if isinstance(exc, groq.APIConnectionError):
            return LLMError(
                code="network_error",
                message="Unable to reach Groq API due to a network error.",
                status_code=503,
            )
        if isinstance(exc, groq.NotFoundError):
            return LLMError(
                code="model_unavailable",
                message="Requested Groq model is not available.",
                status_code=400,
            )
        if isinstance(exc, groq.BadRequestError):
            detail = _sanitize_error_text(str(exc))
            return LLMError(
                code="bad_request",
                message=f"Groq rejected the request: {detail[:200]}",
                status_code=400,
            )
        if isinstance(exc, groq.GroqError):
            return LLMError(
                code="provider_error",
                message="Groq service returned an error.",
                status_code=502,
            )
        logger.warning("Unexpected Groq error type: %s", type(exc).__name__)
        return LLMError(
            code="unexpected_error",
            message=f"Unexpected LLM error ({type(exc).__name__}).",
            status_code=502,
        )

    async def list_models(self, chat_only: bool = True) -> list[ModelInfo]:
        """Query Groq's live /models endpoint and return active models."""
        client = self._get_client()
        try:
            response = await client.models.list()
        except Exception as exc:
            raise self._translate_groq_exception(exc) from exc

        models: list[ModelInfo] = []
        for item in getattr(response, "data", []) or []:
            model_id = getattr(item, "id", None)
            if not model_id:
                continue
            active = getattr(item, "active", True)
            if active is False:
                continue
            capable = _is_chat_capable(model_id)
            if chat_only and not capable:
                continue
            models.append(
                ModelInfo(
                    id=model_id,
                    owned_by=getattr(item, "owned_by", None),
                    context_window=getattr(item, "context_window", None),
                    active=bool(active),
                    chat_capable=capable,
                )
            )
        return sorted(models, key=lambda m: m.id)

    async def resolve_chat_model(self, requested_model: str | None = None) -> str:
        """Verify and select a live supported chat model from Groq's model catalog."""
        available = await self.list_models(chat_only=True)
        if not available:
            raise LLMError(
                code="model_unavailable",
                message="No active chat models returned by Groq.",
                status_code=503,
            )

        available_ids = {m.id for m in available}
        if requested_model:
            cleaned = requested_model.strip()
            if cleaned not in available_ids:
                raise LLMError(
                    code="model_unavailable",
                    message=f"Model '{cleaned}' is not currently supported by your Groq account.",
                    status_code=400,
                )
            return cleaned

        if settings.GROQ_DEFAULT_MODEL in available_ids:
            return settings.GROQ_DEFAULT_MODEL

        # Prefer versatile / 70b / llama / qwen chat models if default isn't listed
        for preferred_hint in ("llama-3.3", "llama-3.1", "qwen", "gpt-oss", "llama"):
            for m in available:
                if preferred_hint in m.id.lower():
                    return m.id
        return available[0].id

    async def chat_completion(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        """Run a non-streaming chat completion (with optional tool calling)."""
        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise self._translate_groq_exception(exc) from exc

        choice = response.choices[0]
        msg = choice.message
        raw_tool_calls = getattr(msg, "tool_calls", None) or []
        parsed_tools = [
            ToolCallRequest(
                id=tc.id,
                name=tc.function.name,
                arguments_json=tc.function.arguments or "{}",
            )
            for tc in raw_tool_calls
        ]
        usage_obj = getattr(response, "usage", None)
        usage = (
            {
                "prompt_tokens": getattr(usage_obj, "prompt_tokens", None),
                "completion_tokens": getattr(usage_obj, "completion_tokens", None),
                "total_tokens": getattr(usage_obj, "total_tokens", None),
            }
            if usage_obj is not None
            else {}
        )
        return LLMResponse(
            content=(getattr(msg, "content", None) or ""),
            model=getattr(response, "model", model),
            tool_calls=parsed_tools,
            finish_reason=getattr(choice, "finish_reason", None),
            usage=usage,
        )

    async def stream_chat_completion(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> AsyncIterator[LLMStreamChunk]:
        """Stream assistant text tokens from Groq."""
        client = self._get_client()
        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            async for chunk in stream:
                if not getattr(chunk, "choices", None):
                    continue
                choice = chunk.choices[0]
                delta_obj = getattr(choice, "delta", None)
                text = getattr(delta_obj, "content", None) or ""
                finish_reason = getattr(choice, "finish_reason", None)
                if text or finish_reason:
                    yield LLMStreamChunk(delta=text, finish_reason=finish_reason)
        except Exception as exc:
            raise self._translate_groq_exception(exc) from exc
