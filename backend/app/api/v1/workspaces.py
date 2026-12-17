"""Tenant-isolated company workspace, RBAC member management, and audit endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.models.audit import AuditLog
from app.models.rbac import Membership, Role
from app.models.user import User
from app.schemas.auth import WorkspaceSummaryOut
from app.schemas.workspace import (
    AuditLogOut,
    MemberAddRequest,
    MemberUpdateRequest,
    WorkspaceCreateRequest,
    WorkspaceDetailOut,
    WorkspaceMemberOut,
)
from app.security.audit import record_audit_log
from app.security.dependencies import (
    TenantContext,
    ensure_default_roles,
    get_current_user,
    get_tenant_context,
    require_roles,
)
from app.security.workspace_service import create_company_workspace, list_user_workspaces

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=list[WorkspaceSummaryOut])
async def list_my_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceSummaryOut]:
    """List only company workspaces where the current user holds an active membership."""
    return await list_user_workspaces(db, current_user.id)


@router.post("", response_model=WorkspaceSummaryOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceSummaryOut:
    """Create a new isolated company workspace and assign the caller as Admin."""
    company, membership = await create_company_workspace(
        db,
        owner=current_user,
        name=payload.name,
        industry=payload.industry,
        ip_address=_client_ip(request),
    )
    await db.commit()
    return WorkspaceSummaryOut(
        company_id=company.id,
        name=company.name,
        slug=company.slug,
        industry=company.industry,
        role="Admin",
        membership_id=membership.id,
    )


@router.get("/{company_id}", response_model=WorkspaceDetailOut)
async def get_workspace_detail(
    tenant: TenantContext = Depends(get_tenant_context),
) -> WorkspaceDetailOut:
    """Return details for the requested company workspace (strictly tenant-isolated)."""
    return WorkspaceDetailOut(
        id=tenant.company.id,
        name=tenant.company.name,
        slug=tenant.company.slug,
        industry=tenant.company.industry,
        is_active=tenant.company.is_active,
        current_user_role=tenant.role_name,
        created_at=tenant.company.created_at,
    )


@router.get("/{company_id}/members", response_model=list[WorkspaceMemberOut])
async def list_workspace_members(
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceMemberOut]:
    """List all members belonging to the current tenant workspace."""
    stmt = (
        select(Membership)
        .options(selectinload(Membership.user), selectinload(Membership.role))
        .where(Membership.company_id == tenant.company.id)
        .order_by(Membership.created_at.asc())
    )
    members = (await db.scalars(stmt)).all()
    return [
        WorkspaceMemberOut(
            membership_id=m.id,
            user_id=m.user.id,
            email=m.user.email,
            full_name=m.user.full_name,
            role=m.role.name,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in members
        if m.user is not None and m.role is not None
    ]


@router.post(
    "/{company_id}/members",
    response_model=WorkspaceMemberOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_workspace_member(
    payload: MemberAddRequest,
    request: Request,
    tenant: TenantContext = Depends(require_roles("Admin", "Manager")),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMemberOut:
    """Add an existing user to this workspace with RBAC checks."""
    if payload.role == "Admin" and tenant.role_name != "Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an Admin can assign the Admin role.",
        )

    target_email = payload.email.strip().lower()
    target_user = await db.scalar(select(User).where(User.email == target_email))
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user must register an account before joining this workspace.",
        )

    role_map = await ensure_default_roles(db)
    target_role = role_map[payload.role]

    existing_membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == target_user.id,
            Membership.company_id == tenant.company.id,
        )
    )
    if existing_membership is not None:
        if existing_membership.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this workspace.",
            )
        existing_membership.role_id = target_role.id
        existing_membership.is_active = True
        membership = existing_membership
    else:
        membership = Membership(
            user_id=target_user.id,
            company_id=tenant.company.id,
            role_id=target_role.id,
            is_active=True,
        )
        db.add(membership)
        await db.flush()

    await record_audit_log(
        db,
        action="workspace.member_added",
        resource_type="membership",
        resource_id=membership.id,
        company_id=tenant.company.id,
        user_id=tenant.user.id,
        details={"target_user_id": target_user.id, "target_email": target_user.email, "role": payload.role},
        ip_address=_client_ip(request),
    )
    await db.commit()
    await db.refresh(membership)

    return WorkspaceMemberOut(
        membership_id=membership.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=target_role.name,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


@router.patch("/{company_id}/members/{membership_id}", response_model=WorkspaceMemberOut)
async def update_workspace_member(
    membership_id: str,
    payload: MemberUpdateRequest,
    request: Request,
    tenant: TenantContext = Depends(require_roles("Admin")),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMemberOut:
    """Update a workspace member's role or active status (Admin only)."""
    membership = await db.scalar(
        select(Membership)
        .options(selectinload(Membership.user), selectinload(Membership.role))
        .where(
            Membership.id == membership_id,
            Membership.company_id == tenant.company.id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Membership not found in this workspace.",
        )

    role_map = await ensure_default_roles(db)
    admin_role = role_map["Admin"]

    new_role_name = payload.role if payload.role is not None else membership.role.name
    new_active = payload.is_active if payload.is_active is not None else membership.is_active

    # Prevent locking a workspace out by removing or demoting its last active Admin.
    was_active_admin = membership.is_active and membership.role_id == admin_role.id
    will_be_active_admin = new_active and new_role_name == "Admin"
    if was_active_admin and not will_be_active_admin:
        active_admin_count = await db.scalar(
            select(func.count(Membership.id)).where(
                Membership.company_id == tenant.company.id,
                Membership.role_id == admin_role.id,
                Membership.is_active.is_(True),
            )
        )
        if (active_admin_count or 0) <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote or deactivate the sole active Admin of a workspace.",
            )

    if payload.role is not None:
        membership.role_id = role_map[payload.role].id
    if payload.is_active is not None:
        membership.is_active = payload.is_active

    await record_audit_log(
        db,
        action="workspace.member_updated",
        resource_type="membership",
        resource_id=membership.id,
        company_id=tenant.company.id,
        user_id=tenant.user.id,
        details={"role": new_role_name, "is_active": new_active},
        ip_address=_client_ip(request),
    )
    await db.commit()

    refreshed = await db.scalar(
        select(Membership)
        .options(selectinload(Membership.user), selectinload(Membership.role))
        .execution_options(populate_existing=True)
        .where(Membership.id == membership.id)
    )
    return WorkspaceMemberOut(
        membership_id=refreshed.id,
        user_id=refreshed.user.id,
        email=refreshed.user.email,
        full_name=refreshed.user.full_name,
        role=refreshed.role.name,
        is_active=refreshed.is_active,
        created_at=refreshed.created_at,
    )


@router.get("/{company_id}/audit-logs", response_model=list[AuditLogOut])
async def list_workspace_audit_logs(
    limit: int = 50,
    tenant: TenantContext = Depends(require_roles("Admin", "Manager")),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogOut]:
    """Return audit logs strictly scoped to the current company workspace."""
    safe_limit = max(1, min(limit, 200))
    stmt = (
        select(AuditLog)
        .where(AuditLog.company_id == tenant.company.id)
        .order_by(AuditLog.created_at.desc())
        .limit(safe_limit)
    )
    logs = (await db.scalars(stmt)).all()
    return [AuditLogOut.model_validate(entry) for entry in logs]


@router.get("/{company_id}/analyst-check")
async def analyst_capability_check(
    tenant: TenantContext = Depends(require_roles("Admin", "Manager", "Analyst")),
) -> dict[str, str]:
    """Verify RBAC access for Analyst+ operational routes inside the isolated tenant."""
    return {
        "company_id": tenant.company.id,
        "company_name": tenant.company.name,
        "role": tenant.role_name,
        "access": "granted",
    }
