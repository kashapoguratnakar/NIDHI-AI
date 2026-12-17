"""Phase 4 tests: Groq dynamic models, error handling, mock mode, tool calling, SSE streaming, and isolation."""

from collections.abc import AsyncGenerator
from types import SimpleNamespace

import groq
import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agent.orchestrator import NidhiCentralAgent
from app.api.v1.chat import get_central_agent
from app.api.v1.llm import get_llm_provider
from app.core.config import settings
from app.database.base import Base
from app.database.session import get_db
from app.llm.base import LLMError
from app.llm.groq_provider import GroqLLMProvider
from app.main import app


@pytest_asyncio.fixture
async def chat_client(tmp_path) -> AsyncGenerator[AsyncClient, None]:
    """Yield an AsyncClient backed by an isolated temporary SQLite database."""
    db_file = (tmp_path / "phase4_test.db").as_posix()
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", future=True)
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        await test_engine.dispose()


async def _setup_user_and_workspace(
    client: AsyncClient,
    *,
    email: str,
    full_name: str,
    company_name: str,
) -> tuple[str, str]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": "StrongPassword123!",
            "company_name": company_name,
        },
    )
    assert res.status_code == 201
    data = res.json()
    return data["access_token"], data["workspaces"][0]["company_id"]


class _FakeModelsAPI:
    def __init__(self, models_list):
        self._models_list = models_list

    async def list(self):
        return SimpleNamespace(data=self._models_list)


class _FakeCompletionsAPI:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        next_item = self._responses.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        if kwargs.get("stream"):
            async def _gen():
                for chunk in next_item:
                    yield chunk

            return _gen()
        return next_item


class _FakeGroqClient:
    def __init__(self, models_list, completion_responses):
        self.models = _FakeModelsAPI(models_list)
        self.chat = SimpleNamespace(completions=_FakeCompletionsAPI(completion_responses))


@pytest.mark.asyncio
async def test_dynamic_model_discovery_and_selection():
    fake_models = [
        SimpleNamespace(id="whisper-large-v3", owned_by="openai", context_window=448, active=True),
        SimpleNamespace(id="llama-guard-3-8b", owned_by="meta", context_window=8192, active=True),
        SimpleNamespace(id="qwen-qwq-32b", owned_by="alibaba", context_window=131072, active=True),
        SimpleNamespace(id="deprecated-model", owned_by="meta", context_window=8192, active=False),
    ]
    provider = GroqLLMProvider(
        api_key="gsk_fake_test_key",
        client=_FakeGroqClient(fake_models, []),
    )

    chat_models = await provider.list_models(chat_only=True)
    assert [m.id for m in chat_models] == ["qwen-qwq-32b"]

    selected = await provider.resolve_chat_model(None)
    assert selected == "qwen-qwq-32b"

    with pytest.raises(LLMError) as exc_info:
        await provider.resolve_chat_model("non-existent-model")
    assert exc_info.value.code == "model_unavailable"
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_groq_error_handling_and_secret_redaction():
    dummy_req = httpx.Request("GET", "https://api.groq.com/openai/v1/models")
    auth_resp = httpx.Response(401, request=dummy_req)
    rate_resp = httpx.Response(429, request=dummy_req)

    # AuthenticationError
    auth_provider = GroqLLMProvider(
        api_key="gsk_secret_should_never_leak",
        client=SimpleNamespace(
            models=SimpleNamespace(
                list=lambda: (_ for _ in ()).throw(
                    groq.AuthenticationError("Invalid API key gsk_secret_should_never_leak", response=auth_resp, body=None)
                )
            )
        ),
    )
    with pytest.raises(LLMError) as auth_err:
        await auth_provider.list_models()
    assert auth_err.value.code == "invalid_api_key"
    assert auth_err.value.status_code == 401
    assert "gsk_secret_should_never_leak" not in auth_err.value.message

    # RateLimitError
    rate_provider = GroqLLMProvider(
        api_key="gsk_secret_should_never_leak",
        client=SimpleNamespace(
            models=SimpleNamespace(
                list=lambda: (_ for _ in ()).throw(
                    groq.RateLimitError("Too many requests", response=rate_resp, body=None)
                )
            )
        ),
    )
    with pytest.raises(LLMError) as rate_err:
        await rate_provider.list_models()
    assert rate_err.value.code == "rate_limit"
    assert rate_err.value.status_code == 429

    # Network error
    net_provider = GroqLLMProvider(
        api_key="gsk_secret_should_never_leak",
        client=SimpleNamespace(
            models=SimpleNamespace(
                list=lambda: (_ for _ in ()).throw(groq.APIConnectionError(request=dummy_req))
            )
        ),
    )
    with pytest.raises(LLMError) as net_err:
        await net_provider.list_models()
    assert net_err.value.code == "network_error"
    assert net_err.value.status_code == 503


@pytest.mark.asyncio
async def test_mock_mode_when_groq_key_missing_and_persistence(chat_client: AsyncClient):
    app.dependency_overrides[get_llm_provider] = lambda: GroqLLMProvider(api_key="")
    app.dependency_overrides[get_central_agent] = lambda: NidhiCentralAgent(
        llm_provider=GroqLLMProvider(api_key="")
    )

    token, company_id = await _setup_user_and_workspace(
        chat_client,
        email="founder@mockco.example.com",
        full_name="Mock Founder",
        company_name="MockCo Inc",
    )
    headers = {"Authorization": f"Bearer {token}"}

    models_res = await chat_client.get("/api/v1/llm/models", headers=headers)
    assert models_res.status_code == 200
    assert models_res.json()["configured"] is False
    assert models_res.json()["mode"] == "mock"

    chat_res = await chat_client.post(
        f"/api/v1/workspaces/{company_id}/chat",
        headers=headers,
        json={"message": "Calculate annualized impact if we recover 4250 per month"},
    )
    assert chat_res.status_code == 200
    body = chat_res.json()
    assert body["mode"] == "mock"
    assert "[MOCK MODE" in body["content"]
    assert "51000.00" in body["content"]
    assert len(body["tool_calls"]) >= 2

    # Conversation and messages persisted in SQLite
    convs_res = await chat_client.get(
        f"/api/v1/workspaces/{company_id}/conversations",
        headers=headers,
    )
    assert convs_res.status_code == 200
    convs = convs_res.json()
    assert len(convs) == 1
    assert convs[0]["id"] == body["conversation_id"]

    detail_res = await chat_client.get(
        f"/api/v1/workspaces/{company_id}/conversations/{body['conversation_id']}",
        headers=headers,
    )
    assert detail_res.status_code == 200
    msgs = detail_res.json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]


@pytest.mark.asyncio
async def test_streaming_sse_and_tool_execution_with_fake_groq(chat_client: AsyncClient):
    fake_models = [
        SimpleNamespace(id="llama-3.3-70b-versatile", owned_by="meta", context_window=131072, active=True)
    ]
    tool_planning_response = SimpleNamespace(
        model="llama-3.3-70b-versatile",
        usage=None,
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content="",
                    tool_calls=[
                        SimpleNamespace(
                            id="call_1",
                            function=SimpleNamespace(
                                name="calculate_financial_metrics",
                                arguments='{"operation": "annualize_monthly", "values": [4250], "currency": "USD"}',
                            ),
                        )
                    ],
                ),
            )
        ],
    )
    stream_chunks = [
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Annualized "), finish_reason=None)]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="impact is $51,000.00."), finish_reason="stop")]),
    ]
    fake_groq = _FakeGroqClient(fake_models, [tool_planning_response, stream_chunks])
    provider = GroqLLMProvider(api_key="gsk_test_only", client=fake_groq)
    app.dependency_overrides[get_central_agent] = lambda: NidhiCentralAgent(llm_provider=provider)

    token, company_id = await _setup_user_and_workspace(
        chat_client,
        email="cfo@streamco.example.com",
        full_name="Stream CFO",
        company_name="StreamCo",
    )
    headers = {"Authorization": f"Bearer {token}"}

    async with chat_client.stream(
        "POST",
        f"/api/v1/workspaces/{company_id}/chat/stream",
        headers=headers,
        json={"message": "Annualize 4250 monthly savings"},
    ) as stream_res:
        assert stream_res.status_code == 200
        raw_sse = (await stream_res.aread()).decode("utf-8")

    assert "event: meta" in raw_sse
    assert "event: tool_call" in raw_sse
    assert "calculate_financial_metrics" in raw_sse
    assert "51000.00" in raw_sse
    assert "event: delta" in raw_sse
    assert "Annualized impact is $51,000.00." in raw_sse.replace("\n", "") or "Annualized " in raw_sse
    assert "event: done" in raw_sse

    # Verify persisted assistant message contains final streamed text and evidence
    convs = (await chat_client.get(f"/api/v1/workspaces/{company_id}/conversations", headers=headers)).json()
    assert len(convs) == 1
    detail = (
        await chat_client.get(
            f"/api/v1/workspaces/{company_id}/conversations/{convs[0]['id']}",
            headers=headers,
        )
    ).json()
    assert detail["messages"][1]["content"] == "Annualized impact is $51,000.00."
    assert detail["messages"][1]["mode"] == "groq"
    assert "51000.00" in detail["messages"][1]["evidence_json"]


@pytest.mark.asyncio
async def test_chat_and_conversation_company_and_user_isolation(chat_client: AsyncClient):
    app.dependency_overrides[get_central_agent] = lambda: NidhiCentralAgent(
        llm_provider=GroqLLMProvider(api_key="")
    )

    # Unauthenticated requests must fail with 401
    assert (await chat_client.get("/api/v1/llm/models")).status_code == 401

    token_a, company_a = await _setup_user_and_workspace(
        chat_client,
        email="alpha@companya.example.com",
        full_name="Alpha User",
        company_name="Company Alpha",
    )
    token_b, _company_b = await _setup_user_and_workspace(
        chat_client,
        email="beta@companyb.example.com",
        full_name="Beta User",
        company_name="Company Beta",
    )

    # User A creates a conversation in Company Alpha
    chat_a = await chat_client.post(
        f"/api/v1/workspaces/{company_a}/chat",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"message": "Confidential Company Alpha question"},
    )
    assert chat_a.status_code == 200
    conv_id = chat_a.json()["conversation_id"]

    # Company Beta user cannot access Company Alpha chat, conversations, or stream
    headers_b = {"Authorization": f"Bearer {token_b}"}
    assert (await chat_client.get(f"/api/v1/workspaces/{company_a}/conversations", headers=headers_b)).status_code == 403
    assert (await chat_client.get(f"/api/v1/workspaces/{company_a}/conversations/{conv_id}", headers=headers_b)).status_code == 403
    assert (await chat_client.delete(f"/api/v1/workspaces/{company_a}/conversations/{conv_id}", headers=headers_b)).status_code == 403
    assert (
        await chat_client.post(
            f"/api/v1/workspaces/{company_a}/chat",
            headers=headers_b,
            json={"message": "Cross-tenant probe"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_live_groq_connectivity_when_configured():
    """Verify real Groq API connectivity only when GROQ_API_KEY is present in .env."""
    if not settings.groq_configured:
        pytest.skip("GROQ_API_KEY is not configured in .env; live Groq probe skipped (mock mode verified separately).")

    provider = GroqLLMProvider()
    models = await provider.list_models(chat_only=True)
    assert len(models) > 0
