"""Pydantic schemas for company workspaces, RBAC members, and audit logs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleLiteral = Literal["Admin", "Manager", "Analyst", "Viewer"]


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    industry: str | None = Field(default=None, max_length=100)


class WorkspaceDetailOut(BaseModel):
    id: str
    name: str
    slug: str
    industry: str | None
    is_active: bool
    current_user_role: str
    created_at: datetime


class MemberAddRequest(BaseModel):
    email: EmailStr
    role: RoleLiteral = "Analyst"


class MemberUpdateRequest(BaseModel):
    role: RoleLiteral | None = None
    is_active: bool | None = None


class WorkspaceMemberOut(BaseModel):
    membership_id: str
    user_id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    company_id: str | None
    user_id: str | None
    action: str
    resource_type: str
    resource_id: str | None
    details_json: str | None
    ip_address: str | None
    created_at: datetime
