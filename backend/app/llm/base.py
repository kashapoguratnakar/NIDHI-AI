"""Provider-agnostic LLM data types and sanitized exception hierarchy."""

from dataclasses import dataclass, field
from typing import Any


class LLMError(Exception):
    """Sanitized LLM provider error safe to surface to API clients and logs."""

    def __init__(self, code: str, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ModelInfo:
    id: str
    owned_by: str | None = None
    context_window: int | None = None
    active: bool = True
    chat_capable: bool = True


@dataclass(frozen=True)
class ToolCallRequest:
    id: str
    name: str
    arguments_json: str


@dataclass
class LLMResponse:
    content: str
    model: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMStreamChunk:
    delta: str = ""
    finish_reason: str | None = None
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
