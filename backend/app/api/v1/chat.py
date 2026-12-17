"""Tenant-isolated conversational AI chat and conversation history endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import NidhiCentralAgent
from app.database.session import get_db
from app.llm.base import LLMError
from app.models.chat import Conversation, Message
from app.schemas.chat import (
    ChatRequest,
    ChatTurnResponse,
    ConversationCreateRequest,
    ConversationDetailOut,
    ConversationOut,
    MessageOut,
)
from app.security.dependencies import TenantContext, get_tenant_context

router = APIRouter(prefix="/workspaces/{company_id}", tags=["chat"])


def get_central_agent() -> NidhiCentralAgent:
    return NidhiCentralAgent()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationOut]:
    """List conversations strictly belonging to the current user in this company."""
    rows = (
        await db.scalars(
            select(Conversation)
            .where(
                Conversation.company_id == tenant.company.id,
                Conversation.user_id == tenant.user.id,
            )
            .order_by(Conversation.updated_at.desc())
        )
    ).all()
    return [ConversationOut.model_validate(row) for row in rows]


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
) -> ConversationOut:
    """Create a new conversation inside the current company workspace."""
    conv = Conversation(
        company_id=tenant.company.id,
        user_id=tenant.user.id,
        title=(payload.title or "New Conversation").strip(),
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailOut:
    """Fetch a conversation and its messages scoped by company and user."""
    conv = await db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.company_id == tenant.company.id,
            Conversation.user_id == tenant.user.id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found in this workspace.",
        )

    msgs = (
        await db.scalars(
            select(Message)
            .where(
                Message.conversation_id == conv.id,
                Message.company_id == tenant.company.id,
            )
            .order_by(Message.created_at.asc())
        )
    ).all()
    return ConversationDetailOut(
        conversation=ConversationOut.model_validate(conv),
        messages=[MessageOut.model_validate(m) for m in msgs],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: str,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Delete a conversation owned by the current user in this workspace."""
    conv = await db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.company_id == tenant.company.id,
            Conversation.user_id == tenant.user.id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found in this workspace.",
        )
    await db.delete(conv)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/chat", response_model=ChatTurnResponse)
async def chat_turn(
    payload: ChatRequest,
    request: Request,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    agent: NidhiCentralAgent = Depends(get_central_agent),
) -> ChatTurnResponse:
    """Execute one synchronous conversational turn with NIDHI AI."""
    try:
        result = await agent.run_turn(
            db,
            tenant=tenant,
            prompt=payload.message,
            conversation_id=payload.conversation_id,
            requested_model=payload.model,
            ip_address=_client_ip(request),
        )
    except LLMError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return ChatTurnResponse(
        conversation_id=result.conversation_id,
        user_message_id=result.user_message_id,
        assistant_message_id=result.assistant_message_id,
        content=result.content,
        model=result.model,
        mode=result.mode,
        tool_calls=result.tool_calls,
        evidence=result.evidence,
    )


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    agent: NidhiCentralAgent = Depends(get_central_agent),
) -> StreamingResponse:
    """Stream NIDHI AI tool status, tokens, and final evidence via SSE."""
    return StreamingResponse(
        agent.stream_turn(
            db,
            tenant=tenant,
            prompt=payload.message,
            conversation_id=payload.conversation_id,
            requested_model=payload.model,
            ip_address=_client_ip(request),
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
