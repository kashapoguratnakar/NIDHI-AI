"""Authentication endpoints: registration, login, and current user identity."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    UserLoginRequest,
    UserMeResponse,
    UserOut,
    UserRegisterRequest,
)
from app.security.audit import record_audit_log
from app.security.dependencies import ensure_default_roles, get_current_user
from app.security.jwt import create_access_token
from app.security.passwords import hash_password, verify_password
from app.security.workspace_service import create_company_workspace, list_user_workspaces

router = APIRouter(prefix="/auth", tags=["authentication"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: UserRegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Register a new user with bcrypt password hashing and optional initial workspace."""
    normalized_email = payload.email.strip().lower()
    existing_user = await db.scalar(select(User).where(User.email == normalized_email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    await ensure_default_roles(db)

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    await db.flush()

    ip = _client_ip(request)
    await record_audit_log(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        details={"email": user.email},
        ip_address=ip,
    )

    if payload.company_name:
        await create_company_workspace(
            db,
            owner=user,
            name=payload.company_name,
            industry=payload.industry,
            ip_address=ip,
        )

    await db.commit()
    await db.refresh(user)

    workspaces = await list_user_workspaces(db, user.id)
    token, expires_in = create_access_token(user_id=user.id, email=user.email)
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        workspaces=workspaces,
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login_user(
    payload: UserLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate an existing user and return a signed JWT access token."""
    normalized_email = payload.email.strip().lower()
    user = await db.scalar(select(User).where(User.email == normalized_email))
    ip = _client_ip(request)

    if user is None or not verify_password(payload.password, user.hashed_password):
        await record_audit_log(
            db,
            action="auth.login_failed",
            resource_type="user",
            user_id=user.id if user else None,
            details={"email": normalized_email},
            ip_address=ip,
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )

    await record_audit_log(
        db,
        action="auth.login_success",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=ip,
    )
    await db.commit()

    workspaces = await list_user_workspaces(db, user.id)
    token, expires_in = create_access_token(user_id=user.id, email=user.email)
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        workspaces=workspaces,
    )


@router.get("/me", response_model=UserMeResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserMeResponse:
    """Return the authenticated user's profile and authorized company workspaces."""
    workspaces = await list_user_workspaces(db, current_user.id)
    return UserMeResponse(
        user=UserOut.model_validate(current_user),
        workspaces=workspaces,
    )
