"""Pydantic schemas for LLM model discovery, conversations, and chat."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LLMModelOut(BaseModel):
    id: str
    owned_by: str | None = None
    context_window: int | None = None
    active: bool = True
    chat_capable: bool = True


class LLMCatalogResponse(BaseModel):
    provider: str
    configured: bool
    mode: str
    default_model: str | None = None
    models: list[LLMModelOut] = Field(default_factory=list)
    error: str | None = None


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default="New Conversation", min_length=1, max_length=200)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    company_id: str
    role: str
    content: str
    model: str | None = None
    mode: str
    tool_calls_json: str | None = None
    evidence_json: str | None = None
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    company_id: str
    user_id: str
    title: str
    model: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut]


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    conversation_id: str | None = None
    model: str | None = Field(default=None, max_length=120)


class ChatTurnResponse(BaseModel):
    conversation_id: str
    user_message_id: str
    assistant_message_id: str
    content: str
    model: str
    mode: str
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
