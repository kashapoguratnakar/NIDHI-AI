"""Shared workspace queries and creation helpers."""

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.company import Company
from app.models.rbac import Membership
from app.models.user import User
from app.schemas.auth import WorkspaceSummaryOut
from app.security.audit import record_audit_log
from app.security.dependencies import ensure_default_roles


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return cleaned[:120] or "workspace"


async def create_company_workspace(
    db: AsyncSession,
    *,
    owner: User,
    name: str,
    industry: str | None = None,
    ip_address: str | None = None,
) -> tuple[Company, Membership]:
    """Create a company workspace and assign the creator as its Admin."""
    role_map = await ensure_default_roles(db)
    admin_role = role_map["Admin"]

    base_slug = _slugify(name)
    existing = await db.scalar(select(Company).where(Company.slug == base_slug))
    slug = base_slug if existing is None else f"{base_slug}-{uuid.uuid4().hex[:6]}"

    company = Company(
        name=name.strip(),
        slug=slug,
        industry=industry.strip() if industry else None,
        is_active=True,
    )
    db.add(company)
    await db.flush()

    membership = Membership(
        user_id=owner.id,
        company_id=company.id,
        role_id=admin_role.id,
        is_active=True,
    )
    db.add(membership)
    await db.flush()

    await record_audit_log(
        db,
        action="workspace.created",
        resource_type="company",
        resource_id=company.id,
        company_id=company.id,
        user_id=owner.id,
        details={"company_name": company.name, "slug": company.slug, "role": "Admin"},
        ip_address=ip_address,
    )
    return company, membership


async def list_user_workspaces(db: AsyncSession, user_id: str) -> list[WorkspaceSummaryOut]:
    """Return all active company workspaces accessible to the given user."""
    stmt = (
        select(Membership)
        .options(selectinload(Membership.company), selectinload(Membership.role))
        .where(
            Membership.user_id == user_id,
            Membership.is_active.is_(True),
        )
        .order_by(Membership.created_at.asc())
    )
    memberships = (await db.scalars(stmt)).all()
    return [
        WorkspaceSummaryOut(
            company_id=m.company.id,
            name=m.company.name,
            slug=m.company.slug,
            industry=m.company.industry,
            role=m.role.name,
            membership_id=m.id,
        )
        for m in memberships
        if m.company is not None and m.company.is_active and m.role is not None
    ]
