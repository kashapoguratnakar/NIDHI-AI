"""Phase 3 tests: authentication, bcrypt hashing, JWT, RBAC, audit logs, and tenant isolation."""

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.user import User


@pytest_asyncio.fixture
async def auth_client(tmp_path) -> AsyncGenerator[tuple[AsyncClient, async_sessionmaker[AsyncSession]], None]:
    """Yield an AsyncClient wired to an isolated temporary SQLite database."""
    db_file = (tmp_path / "phase3_test.db").as_posix()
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
            yield client, session_factory
    finally:
        app.dependency_overrides.clear()
        await test_engine.dispose()


async def _register(
    client: AsyncClient,
    *,
    email: str,
    full_name: str,
    password: str = "StrongPass123!",
    company_name: str | None = None,
):
    payload: dict[str, str] = {
        "email": email,
        "full_name": full_name,
        "password": password,
    }
    if company_name:
        payload["company_name"] = company_name
    return await client.post("/api/v1/auth/register", json=payload)


@pytest.mark.asyncio
async def test_registration_password_hashing_and_login_audit(auth_client):
    client, session_factory = auth_client

    reg_res = await _register(
        client,
        email="alice@acme.example.com",
        full_name="Alice Admin",
        password="SuperSecretPassword99!",
        company_name="Acme Corp",
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["access_token"]
    assert "hashed_password" not in reg_data["user"]
    assert "password" not in reg_data["user"]
    assert len(reg_data["workspaces"]) == 1
    assert reg_data["workspaces"][0]["role"] == "Admin"

    # Duplicate email must fail with 409
    dup_res = await _register(client, email="ALICE@acme.example.com", full_name="Dup Alice")
    assert dup_res.status_code == 409

    # Verify stored password in DB is bcrypt-hashed, never plain text
    async with session_factory() as session:
        user_row = await session.scalar(select(User).where(User.email == "alice@acme.example.com"))
        assert user_row is not None
        assert user_row.hashed_password != "SuperSecretPassword99!"
        assert user_row.hashed_password.startswith("$2")

    # Wrong password must fail with 401
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@acme.example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds and /me returns user + workspace
    ok_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@acme.example.com", "password": "SuperSecretPassword99!"},
    )
    assert ok_login.status_code == 200
    token = ok_login.json()["access_token"]

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "alice@acme.example.com"

    # Verify audit logs recorded registration, failed login, and successful login without secrets
    async with session_factory() as session:
        actions = (await session.scalars(select(AuditLog.action))).all()
        assert "user.registered" in actions
        assert "workspace.created" in actions
        assert "auth.login_failed" in actions
        assert "auth.login_success" in actions
        all_details = (await session.scalars(select(AuditLog.details_json))).all()
        for detail in all_details:
            if detail:
                assert "SuperSecretPassword99!" not in detail
                assert "WrongPassword!" not in detail


@pytest.mark.asyncio
async def test_unauthenticated_and_invalid_jwt_rejected(auth_client):
    client, _ = auth_client

    no_auth = await client.get("/api/v1/auth/me")
    assert no_auth.status_code == 401

    bad_jwt = await client.get(
        "/api/v1/workspaces",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert bad_jwt.status_code == 401


@pytest.mark.asyncio
async def test_strict_company_tenant_isolation(auth_client):
    client, _ = auth_client

    # User A creates Company A
    res_a = await _register(
        client,
        email="owner_a@companya.example.com",
        full_name="Owner A",
        company_name="Company A",
    )
    token_a = res_a.json()["access_token"]
    company_a_id = res_a.json()["workspaces"][0]["company_id"]

    # User B creates Company B
    res_b = await _register(
        client,
        email="owner_b@companyb.example.com",
        full_name="Owner B",
        company_name="Company B",
    )
    token_b = res_b.json()["access_token"]
    company_b_id = res_b.json()["workspaces"][0]["company_id"]

    # Each user only sees their own workspace in /workspaces
    ws_a = await client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token_a}"})
    assert ws_a.status_code == 200
    assert [w["company_id"] for w in ws_a.json()] == [company_a_id]

    # User A cannot read Company B detail, members, audit logs, or analyst endpoints
    headers_a = {"Authorization": f"Bearer {token_a}"}
    assert (await client.get(f"/api/v1/workspaces/{company_b_id}", headers=headers_a)).status_code == 403
    assert (await client.get(f"/api/v1/workspaces/{company_b_id}/members", headers=headers_a)).status_code == 403
    assert (await client.get(f"/api/v1/workspaces/{company_b_id}/audit-logs", headers=headers_a)).status_code == 403
    assert (await client.get(f"/api/v1/workspaces/{company_b_id}/analyst-check", headers=headers_a)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/workspaces/{company_b_id}/members",
            headers=headers_a,
            json={"email": "owner_a@companya.example.com", "role": "Admin"},
        )
    ).status_code == 403

    # User B can read Company B normally
    assert (
        await client.get(f"/api/v1/workspaces/{company_b_id}", headers={"Authorization": f"Bearer {token_b}"})
    ).status_code == 200


@pytest.mark.asyncio
async def test_rbac_roles_and_last_admin_protection(auth_client):
    client, _ = auth_client

    # Register Admin, Manager, Analyst, and Viewer users
    admin_res = await _register(
        client,
        email="admin@org.example.com",
        full_name="Admin User",
        company_name="Org One",
    )
    admin_token = admin_res.json()["access_token"]
    company_id = admin_res.json()["workspaces"][0]["company_id"]
    admin_membership_id = admin_res.json()["workspaces"][0]["membership_id"]

    mgr_token = (await _register(client, email="manager@org.example.com", full_name="Manager User")).json()["access_token"]
    analyst_token = (await _register(client, email="analyst@org.example.com", full_name="Analyst User")).json()["access_token"]
    viewer_token = (await _register(client, email="viewer@org.example.com", full_name="Viewer User")).json()["access_token"]

    admin_hdrs = {"Authorization": f"Bearer {admin_token}"}
    mgr_hdrs = {"Authorization": f"Bearer {mgr_token}"}
    analyst_hdrs = {"Authorization": f"Bearer {analyst_token}"}
    viewer_hdrs = {"Authorization": f"Bearer {viewer_token}"}

    # Admin adds Manager and Viewer
    add_mgr = await client.post(
        f"/api/v1/workspaces/{company_id}/members",
        headers=admin_hdrs,
        json={"email": "manager@org.example.com", "role": "Manager"},
    )
    assert add_mgr.status_code == 201

    add_viewer = await client.post(
        f"/api/v1/workspaces/{company_id}/members",
        headers=admin_hdrs,
        json={"email": "viewer@org.example.com", "role": "Viewer"},
    )
    assert add_viewer.status_code == 201
    viewer_membership_id = add_viewer.json()["membership_id"]

    # Manager can add an Analyst, but cannot assign Admin role
    add_analyst = await client.post(
        f"/api/v1/workspaces/{company_id}/members",
        headers=mgr_hdrs,
        json={"email": "analyst@org.example.com", "role": "Analyst"},
    )
    assert add_analyst.status_code == 201

    mgr_promote_admin = await client.post(
        f"/api/v1/workspaces/{company_id}/members",
        headers=mgr_hdrs,
        json={"email": "viewer@org.example.com", "role": "Admin"},
    )
    assert mgr_promote_admin.status_code == 403

    # Viewer can read workspace & members, but cannot access Analyst or Admin/Manager routes
    assert (await client.get(f"/api/v1/workspaces/{company_id}", headers=viewer_hdrs)).status_code == 200
    assert (await client.get(f"/api/v1/workspaces/{company_id}/members", headers=viewer_hdrs)).status_code == 200
    assert (await client.get(f"/api/v1/workspaces/{company_id}/analyst-check", headers=viewer_hdrs)).status_code == 403
    assert (await client.get(f"/api/v1/workspaces/{company_id}/audit-logs", headers=viewer_hdrs)).status_code == 403

    # Analyst can access analyst-check, but cannot view audit logs or update member roles
    assert (await client.get(f"/api/v1/workspaces/{company_id}/analyst-check", headers=analyst_hdrs)).status_code == 200
    assert (await client.get(f"/api/v1/workspaces/{company_id}/audit-logs", headers=analyst_hdrs)).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/workspaces/{company_id}/members/{viewer_membership_id}",
            headers=analyst_hdrs,
            json={"role": "Analyst"},
        )
    ).status_code == 403

    # Manager can view audit logs, but cannot patch member roles (Admin-only)
    audit_res = await client.get(f"/api/v1/workspaces/{company_id}/audit-logs", headers=mgr_hdrs)
    assert audit_res.status_code == 200
    assert len(audit_res.json()) >= 4

    assert (
        await client.patch(
            f"/api/v1/workspaces/{company_id}/members/{viewer_membership_id}",
            headers=mgr_hdrs,
            json={"role": "Analyst"},
        )
    ).status_code == 403

    # Sole Admin cannot demote themselves; Admin can promote Viewer -> Analyst
    demote_sole_admin = await client.patch(
        f"/api/v1/workspaces/{company_id}/members/{admin_membership_id}",
        headers=admin_hdrs,
        json={"role": "Viewer"},
    )
    assert demote_sole_admin.status_code == 400

    promote_viewer = await client.patch(
        f"/api/v1/workspaces/{company_id}/members/{viewer_membership_id}",
        headers=admin_hdrs,
        json={"role": "Analyst"},
    )
    assert promote_viewer.status_code == 200
    assert promote_viewer.json()["role"] == "Analyst"
