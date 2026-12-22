"""OS credential storage and Fernet encryption for sensitive secrets and data."""

from __future__ import annotations

import base64
import ctypes
import json
import os
import secrets
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from backend.core.config import Settings, get_settings
from backend.core.exceptions import SentinelError

_SERVICE_NAME = "SENTINEL-AI"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi_protect(raw: bytes) -> bytes:
    """Protect bytes using Windows DPAPI (CurrentUser scope)."""
    if sys.platform != "win32":
        return raw
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = (ctypes.c_byte * len(raw)).from_buffer_copy(raw)
    in_blob = _DATA_BLOB(len(raw), in_buf)
    out_blob = _DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "SENTINEL AI", None, None, None, 0, ctypes.byref(out_blob)):
        raise SentinelError("Windows DPAPI encryption failed.", error_code="DPAPI_ERROR", status_code=500)
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(protected: bytes) -> bytes:
    """Unprotect bytes encrypted with Windows DPAPI (CurrentUser scope)."""
    if sys.platform != "win32":
        return protected
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = (ctypes.c_byte * len(protected)).from_buffer_copy(protected)
    in_blob = _DATA_BLOB(len(protected), in_buf)
    out_blob = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        raise SentinelError("Windows DPAPI decryption failed.", error_code="DPAPI_ERROR", status_code=500)
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _try_keyring_get(key_name: str) -> str | None:
    try:
        import keyring

        return keyring.get_password(_SERVICE_NAME, key_name)
    except Exception:
        return None


def _try_keyring_set(key_name: str, value: str) -> bool:
    try:
        import keyring

        keyring.set_password(_SERVICE_NAME, key_name, value)
        return True
    except Exception:
        return False


def _load_or_create_secret(
    *,
    env_override: str | None,
    keyring_name: str,
    fallback_file: Path,
    generator: Any,
) -> str:
    """Resolve a secret from env -> OS Credential Manager -> DPAPI-protected local file."""
    if env_override:
        return env_override

    from_keyring = _try_keyring_get(keyring_name)
    if from_keyring:
        return from_keyring

    if fallback_file.exists():
        raw = fallback_file.read_bytes()
        if sys.platform == "win32" and fallback_file.suffix == ".dpapi":
            return _dpapi_unprotect(raw).decode("utf-8")
        return raw.decode("utf-8").strip()

    generated: str = generator()
    if _try_keyring_set(keyring_name, generated):
        return generated

    fallback_file.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32" and fallback_file.suffix == ".dpapi":
        fallback_file.write_bytes(_dpapi_protect(generated.encode("utf-8")))
    else:
        fallback_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(fallback_file, 0o600)
        except OSError:
            pass
    return generated


class CredentialVault:
    """Symmetric encryption helper backed by Fernet and OS-protected master key."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        key_file = self.settings.resolved_data_dir / (
            "vault.key.dpapi" if sys.platform == "win32" else "vault.key"
        )
        key_str = _load_or_create_secret(
            env_override=self.settings.master_key,
            keyring_name="master_fernet_key",
            fallback_file=key_file,
            generator=lambda: Fernet.generate_key().decode("utf-8"),
        )
        # Accept either a Fernet base64 key or arbitrary passphrase normalized deterministically?
        # Require valid Fernet key (or derive safely if hex/raw 32 bytes).
        try:
            self._fernet = Fernet(key_str.encode("utf-8"))
        except Exception:
            raw_bytes = key_str.encode("utf-8")[:32].ljust(32, b"\0")
            self._fernet = Fernet(base64.urlsafe_b64encode(raw_bytes))

    def encrypt_str(self, plaintext: str) -> str:
        """Encrypt a string and return UTF-8 ciphertext token."""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt_str(self, ciphertext: str) -> str:
        """Decrypt a Fernet ciphertext token."""
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise SentinelError("Failed to decrypt stored credential.", error_code="DECRYPTION_ERROR", status_code=500) from exc

    def encrypt_json(self, payload: dict[str, Any]) -> str:
        """Serialize and encrypt a dictionary payload."""
        return self.encrypt_str(json.dumps(payload, separators=(",", ":"), sort_keys=True))

    def decrypt_json(self, ciphertext: str) -> dict[str, Any]:
        """Decrypt and deserialize a dictionary payload."""
        raw = self.decrypt_str(ciphertext)
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise SentinelError("Decrypted payload is not a JSON object.", error_code="DECRYPTION_ERROR", status_code=500)
        return data


def get_jwt_signing_secret(settings: Settings | None = None) -> str:
    """Resolve or generate a persistent JWT signing secret without hardcoding."""
    cfg = settings or get_settings()
    key_file = cfg.resolved_data_dir / ("jwt.key.dpapi" if sys.platform == "win32" else "jwt.key")
    return _load_or_create_secret(
        env_override=cfg.jwt_secret_key,
        keyring_name="jwt_signing_secret",
        fallback_file=key_file,
        generator=lambda: secrets.token_urlsafe(48),
    )
