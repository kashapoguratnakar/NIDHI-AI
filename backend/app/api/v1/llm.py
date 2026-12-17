"""LLM provider discovery endpoints (authenticated, never exposes API keys)."""

from fastapi import APIRouter, Depends

from app.llm.base import LLMError
from app.llm.groq_provider import GroqLLMProvider
from app.models.user import User
from app.schemas.chat import LLMCatalogResponse, LLMModelOut
from app.security.dependencies import get_current_user

router = APIRouter(prefix="/llm", tags=["llm"])


def get_llm_provider() -> GroqLLMProvider:
    return GroqLLMProvider()


@router.get("/models", response_model=LLMCatalogResponse)
async def list_llm_models(
    _current_user: User = Depends(get_current_user),
    provider: GroqLLMProvider = Depends(get_llm_provider),
) -> LLMCatalogResponse:
    """Dynamically query available Groq chat models when configured."""
    if not provider.is_configured:
        return LLMCatalogResponse(
            provider="groq",
            configured=False,
            mode="mock",
            default_model=None,
            models=[],
            error="GROQ_API_KEY is not configured in .env; chat runs in labeled mock mode.",
        )

    try:
        models = await provider.list_models(chat_only=True)
        resolved_default = await provider.resolve_chat_model(None)
        return LLMCatalogResponse(
            provider="groq",
            configured=True,
            mode="groq",
            default_model=resolved_default,
            models=[
                LLMModelOut(
                    id=m.id,
                    owned_by=m.owned_by,
                    context_window=m.context_window,
                    active=m.active,
                    chat_capable=m.chat_capable,
                )
                for m in models
            ],
            error=None,
        )
    except LLMError as exc:
        return LLMCatalogResponse(
            provider="groq",
            configured=True,
            mode="error",
            default_model=None,
            models=[],
            error=exc.message,
        )
