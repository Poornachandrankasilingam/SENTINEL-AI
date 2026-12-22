"""Authentication and RBAC schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RoleType = Literal["admin", "analyst", "viewer"]


class AuthStatusResponse(BaseModel):
    """Indicates whether an initial administrator has been provisioned."""

    initialized: bool
    ipc_token_required: bool
    demo_mode: bool


class SetupAdminRequest(BaseModel):
    """One-time local administrator bootstrap request."""

    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    full_name: str = Field(min_length=2, max_length=128)
    email: str | None = Field(default=None, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    """Local credential login request."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserCreateRequest(BaseModel):
    """Admin-only user creation request."""

    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    full_name: str = Field(min_length=2, max_length=128)
    email: str | None = Field(default=None, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)
    role: RoleType = "analyst"


class UserResponse(BaseModel):
    """Public user representation (never includes password hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    email: str | None
    full_name: str
    role: str
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT session response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
