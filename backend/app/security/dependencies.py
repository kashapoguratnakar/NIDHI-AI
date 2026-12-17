"""FastAPI authentication, tenant isolation, and RBAC dependencies."""

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.models.company import Company
from app.models.rbac import Membership, Role, VALID_ROLE_NAMES
from app.models.user import User
from app.security.jwt import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)

_ROLE_DESCRIPTIONS = {
    "Admin": "Full workspace control, user & role management, approvals, and audit access.",
    "Manager": "Manage operations, invite non-admin members, review recommendations, and view audit logs.",
    "Analyst": "Run intelligence analyses, query AI agent, and draft recommendations.",
    "Viewer": "Read-only access to company dashboards and reports.",
}


@dataclass(frozen=True)
class TenantContext:
    """Authenticated user bound to a verified company membership and role."""

    user: User
    company: Company
    membership: Membership
    role_name: str


async def ensure_default_roles(db: AsyncSession) -> dict[str, Role]:
    """Ensure the four RBAC roles exist and return a {name: Role} mapping."""
    existing = (await db.scalars(select(Role))).all()
    role_map = {role.name: role for role in existing}
    created = False
    for name in VALID_ROLE_NAMES:
        if name not in role_map:
            role = Role(name=name, description=_ROLE_DESCRIPTIONS[name])
            db.add(role)
            role_map[name] = role
            created = True
    if created:
        await db.flush()
    return role_map


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate caller from Bearer JWT and verify the user account is active."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id = str(payload["sub"])

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def get_tenant_context(
    company_id: str = Path(..., description="Target company workspace ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TenantContext:
    """Enforce company-level tenant isolation by verifying active membership."""
    stmt = (
        select(Membership)
        .options(selectinload(Membership.company), selectinload(Membership.role))
        .where(
            Membership.user_id == current_user.id,
            Membership.company_id == company_id,
            Membership.is_active.is_(True),
        )
    )
    membership = await db.scalar(stmt)
    if (
        membership is None
        or membership.company is None
        or not membership.company.is_active
        or membership.role is None
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not an active member of this company workspace.",
        )

    return TenantContext(
        user=current_user,
        company=membership.company,
        membership=membership,
        role_name=membership.role.name,
    )


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing one of the allowed RBAC roles within the tenant."""
    invalid = [role for role in allowed_roles if role not in VALID_ROLE_NAMES]
    if invalid:
        raise ValueError(f"Unknown RBAC role(s): {invalid}")

    async def _role_guard(
        tenant: TenantContext = Depends(get_tenant_context),
    ) -> TenantContext:
        if tenant.role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return tenant

    return _role_guard
