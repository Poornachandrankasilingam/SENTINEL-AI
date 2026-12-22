"""Authentication, password hashing, JWT issuance, IPC checks, and RBAC dependencies."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.core.exceptions import AuthenticationError, AuthorizationError
from backend.database.session import get_db_session
from backend.models.entities import User
from backend.security.crypto import get_jwt_signing_secret

_PBKDF2_ITERATIONS = 600_000
_BEARER_SCHEME = HTTPBearer(auto_error=False)
_EPHEMERAL_IPC_TOKEN: str | None = None


def reset_ephemeral_ipc_token() -> None:
    """Reset any cached ephemeral IPC token when settings change."""
    global _EPHEMERAL_IPC_TOKEN
    _EPHEMERAL_IPC_TOKEN = None


def get_active_ipc_token() -> str | None:
    """Return configured IPC token, generating an ephemeral one if required and unset."""
    global _EPHEMERAL_IPC_TOKEN
    settings = get_settings()
    if settings.ipc_token:
        return settings.ipc_token
    if not settings.require_ipc_token:
        return None
    if _EPHEMERAL_IPC_TOKEN is None:
        _EPHEMERAL_IPC_TOKEN = secrets.token_urlsafe(32)
    return _EPHEMERAL_IPC_TOKEN


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 digest."""
    try:
        scheme, iter_str, salt_b64, expected_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(expected_b64)
    except Exception:
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def create_access_token(user: User) -> tuple[str, int]:
    """Create a signed JWT access token and return `(token, expires_in_seconds)`."""
    settings = get_settings()
    secret = get_jwt_signing_secret(settings)
    now = datetime.now(timezone.utc)
    ttl_seconds = settings.jwt_expire_minutes * 60
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)
    return token, ttl_seconds


def decode_access_token(token: str) -> dict[str, str]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    secret = get_jwt_signing_secret(settings)
    try:
        payload = jwt.decode(token, secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Session token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid authentication token.") from exc

    if not payload.get("sub"):
        raise AuthenticationError("Malformed authentication token.")
    return payload


async def verify_ipc_token(
    x_sentinel_token: str | None = Header(default=None, alias="X-Sentinel-Token"),
) -> None:
    """Validate the desktop-to-backend local IPC token when IPC enforcement is active."""
    expected = get_active_ipc_token()
    if expected is None:
        return
    if not x_sentinel_token or not hmac.compare_digest(x_sentinel_token, expected):
        raise AuthenticationError("Invalid or missing local desktop IPC token.")


async def get_current_user(
    _: None = Depends(verify_ipc_token),
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
    db: AsyncSession = Depends(get_db_session),
) -> User:
    """Resolve and validate the authenticated user from Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Bearer authentication token is required.")

    payload = decode_access_token(credentials.credentials)
    user_id = payload["sub"]
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise AuthenticationError("User account is inactive or does not exist.")
    return user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    """Create a FastAPI dependency enforcing role-based access control."""

    async def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise AuthorizationError(
                f"Role '{current_user.role}' is not authorized for this operation.",
                details={"required_roles": list(allowed_roles)},
            )
        return current_user

    return _role_guard
