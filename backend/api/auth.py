"""Local authentication, initial admin setup, and RBAC user management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.core.exceptions import AuthenticationError, ConflictError
from backend.database.base import utc_now
from backend.database.session import get_db_session
from backend.models.entities import User
from backend.schemas.auth import (
    AuthStatusResponse,
    LoginRequest,
    SetupAdminRequest,
    TokenResponse,
    UserCreateRequest,
    UserResponse,
)
from backend.security.auth import (
    create_access_token,
    get_active_ipc_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_ipc_token,
    verify_password,
)
from backend.services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse, dependencies=[Depends(verify_ipc_token)])
async def auth_status(db: AsyncSession = Depends(get_db_session)) -> AuthStatusResponse:
    """Check whether initial administrator setup has been completed."""
    settings = get_settings()
    user_count = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    return AuthStatusResponse(
        initialized=user_count > 0,
        ipc_token_required=get_active_ipc_token() is not None,
        demo_mode=settings.demo_mode,
    )


@router.post("/setup", response_model=TokenResponse, dependencies=[Depends(verify_ipc_token)])
async def setup_initial_admin(
    payload: SetupAdminRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Provision the initial local Administrator account when no users exist yet."""
    existing_count = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    if existing_count > 0:
        raise ConflictError("SENTINEL AI already has registered users; initial setup is locked.")

    admin = User(
        username=payload.username,
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role="admin",
        is_active=True,
        last_login_at=utc_now(),
    )
    db.add(admin)
    await db.flush()
    await record_audit_log(
        db,
        actor_type="user",
        actor_id=admin.id,
        action="auth.setup.admin_created",
        resource_type="user",
        resource_id=admin.id,
        ip_address=request.client.host if request.client else None,
        details={"username": admin.username, "role": admin.role},
    )
    await db.commit()
    await db.refresh(admin)

    token, expires_in = create_access_token(admin)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserResponse.model_validate(admin))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(verify_ipc_token)])
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Authenticate an existing local user and issue a signed JWT."""
    result = await db.execute(select(User).where(User.username == payload.username))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.hashed_password):
        await record_audit_log(
            db,
            actor_type="system",
            actor_id=payload.username,
            action="auth.login.failed",
            resource_type="user",
            outcome="failure",
            ip_address=request.client.host if request.client else None,
            details={"username": payload.username},
        )
        await db.commit()
        raise AuthenticationError("Invalid username or password.")

    user.last_login_at = utc_now()
    await record_audit_log(
        db,
        actor_type="user",
        actor_id=user.id,
        action="auth.login.success",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
        details={"username": user.username, "role": user.role},
    )
    await db.commit()
    await db.refresh(user)

    token, expires_in = create_access_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse, dependencies=[Depends(verify_ipc_token)])
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return currently authenticated user profile."""
    return UserResponse.model_validate(current_user)


@router.get("/users", response_model=list[UserResponse], dependencies=[Depends(verify_ipc_token)])
async def list_users(
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> list[UserResponse]:
    """List local user accounts (admin only)."""
    users = (await db.execute(select(User).order_by(User.created_at.asc()))).scalars().all()
    return [UserResponse.model_validate(u) for u in users]


@router.post("/users", response_model=UserResponse, dependencies=[Depends(verify_ipc_token)])
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    """Create an additional analyst/viewer/admin account (admin only)."""
    duplicate = (await db.execute(select(User).where(User.username == payload.username))).scalar_one_or_none()
    if duplicate is not None:
        raise ConflictError(f"Username '{payload.username}' already exists.")

    user = User(
        username=payload.username,
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    await record_audit_log(
        db,
        actor_type="user",
        actor_id=current_user.id,
        action="auth.user.create",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
        details={"username": user.username, "role": user.role},
    )
    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)
