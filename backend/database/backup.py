"""Database backup and verified restore utilities (SQLite local backups)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from backend.core.config import Settings, get_settings
from backend.core.exceptions import ConflictError, NotFoundError, SentinelError


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_sqlite_path(settings: Settings) -> Path:
    """Extract filesystem path from a SQLite SQLAlchemy URL."""
    url = settings.sync_database_url
    if not url.startswith("sqlite:///"):
        raise SentinelError(
            "Online file backup is currently supported for SQLite deployments; use pg_dump for PostgreSQL.",
            error_code="UNSUPPORTED_DB_BACKUP",
            status_code=400,
        )
    raw_path = unquote(url.removeprefix("sqlite:///"))
    if raw_path == ":memory:":
        raise SentinelError("Cannot back up an in-memory SQLite database.", error_code="IN_MEMORY_DB", status_code=400)
    return Path(raw_path)


def create_database_backup(settings: Settings | None = None, label: str | None = None) -> dict[str, Any]:
    """Create a consistent SQLite hot backup and SHA-256 manifest."""
    cfg = settings or get_settings()
    source_path = resolve_sqlite_path(cfg)
    if not source_path.exists():
        raise NotFoundError("Active SQLite database file does not exist yet.")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_label = "".join(c for c in (label or "manual") if c.isalnum() or c in ("-", "_"))[:32] or "manual"
    filename = f"sentinel-backup-{timestamp}-{safe_label}.db"
    target_path = cfg.backups_dir / filename

    src_conn = sqlite3.connect(str(source_path))
    dst_conn = sqlite3.connect(str(target_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    checksum = _sha256_file(target_path)
    manifest = {
        "filename": filename,
        "size_bytes": target_path.stat().st_size,
        "sha256": checksum,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "label": safe_label,
    }
    manifest_path = target_path.with_suffix(".db.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def list_database_backups(settings: Settings | None = None) -> list[dict[str, Any]]:
    """List recorded database backups sorted newest-first."""
    cfg = settings or get_settings()
    backups: list[dict[str, Any]] = []
    for db_file in sorted(cfg.backups_dir.glob("*.db"), reverse=True):
        manifest_path = db_file.with_suffix(".db.json")
        if manifest_path.exists():
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            data = {
                "filename": db_file.name,
                "size_bytes": db_file.stat().st_size,
                "sha256": _sha256_file(db_file),
                "created_at": datetime.fromtimestamp(db_file.stat().st_mtime, tz=timezone.utc).isoformat(),
                "label": "legacy",
            }
        backups.append(data)
    return backups


def restore_database_backup(filename: str, settings: Settings | None = None) -> dict[str, Any]:
    """Verify backup integrity and restore it safely into the active SQLite database."""
    cfg = settings or get_settings()
    if "/" in filename or "\\" in filename or ".." in filename:
        raise SentinelError("Invalid backup filename.", error_code="INVALID_BACKUP_NAME", status_code=400)

    backup_path = (cfg.backups_dir / filename).resolve()
    if backup_path.parent != cfg.backups_dir.resolve() or not backup_path.exists():
        raise NotFoundError(f"Backup '{filename}' not found.")

    manifest_path = backup_path.with_suffix(".db.json")
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = manifest.get("sha256")
        actual = _sha256_file(backup_path)
        if expected and expected != actual:
            raise ConflictError("Backup integrity check failed (SHA-256 mismatch).")

    target_path = resolve_sqlite_path(cfg)
    src_conn = sqlite3.connect(str(backup_path))
    dst_conn = sqlite3.connect(str(target_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return {
        "restored_from": filename,
        "target_database": str(target_path),
        "restored_at": datetime.now(timezone.utc).isoformat(),
    }
