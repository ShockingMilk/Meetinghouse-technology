"""Safe, operator-run SQLite backup helpers."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from django.apps import apps
from django.conf import settings


FORMAT_VERSION = 1
DATABASE_FILENAME = "database.sqlite3"
MANIFEST_FILENAME = "manifest.json"


class BackupError(Exception):
    """A backup operation failed or its input is unsafe."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_tables() -> set[str]:
    return {
        model._meta.db_table
        for model in apps.get_models()
        if model._meta.managed and not model._meta.proxy
    }


def _inspect_database(path: Path) -> tuple[int, list[str]]:
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
            raise BackupError("Database backup is missing, empty, or not a regular file.")
    except OSError as exc:
        raise BackupError("Database backup cannot be accessed.") from exc
    uri = f"file:{quote(str(path.resolve()))}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise BackupError("SQLite integrity check failed.")
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            expected = _expected_tables()
            missing = sorted(expected - tables)
            if missing:
                raise BackupError("Backup is missing expected Django tables: " + ", ".join(missing))
            if "django_migrations" not in tables:
                raise BackupError("Backup is missing Django migration state.")
            migrations = connection.execute(
                "SELECT app, name, applied FROM django_migrations ORDER BY app, name"
            ).fetchall()
            if not migrations:
                raise BackupError("Backup does not contain applied Django migrations.")
            migration_state = [f"{app}.{name}" for app, name, _ in migrations]
    except sqlite3.Error as exc:
        raise BackupError("SQLite could not read or verify the backup database.") from exc
    return len(migration_state), migration_state


def _git_revision() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=settings.BASE_DIR,
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        ).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def verify_backup(bundle: Path) -> dict:
    """Verify a backup bundle without revealing database contents."""
    bundle = Path(bundle)
    if bundle.is_symlink() or not bundle.is_dir():
        raise BackupError("Select a backup bundle directory.")
    manifest_path = bundle / MANIFEST_FILENAME
    database_path = bundle / DATABASE_FILENAME
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise BackupError("Backup manifest is missing or unsafe.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BackupError("Backup manifest cannot be read.") from exc
    if not isinstance(manifest, dict) or not isinstance(manifest.get("verification"), dict):
        raise BackupError("Backup manifest has an invalid structure.")
    if not isinstance(manifest.get("schema"), dict):
        raise BackupError("Backup manifest has an invalid schema section.")
    if manifest.get("format_version") != FORMAT_VERSION:
        raise BackupError("Unsupported backup format version.")
    if manifest.get("database_file") != DATABASE_FILENAME:
        raise BackupError("Manifest database filename is invalid.")
    if manifest.get("verification", {}).get("result") != "passed":
        raise BackupError("Backup manifest does not record successful verification.")
    if database_path.is_symlink() or not database_path.is_file():
        raise BackupError("Backup database is missing or unsafe.")
    try:
        size = database_path.stat().st_size
        checksum = sha256_file(database_path)
    except OSError as exc:
        raise BackupError("Backup database cannot be read.") from exc
    if not size or size != manifest.get("database_size_bytes"):
        raise BackupError("Backup database size does not match its manifest.")
    if checksum != manifest.get("sha256"):
        raise BackupError("Backup checksum does not match its manifest.")
    migration_count, migrations = _inspect_database(database_path)
    schema = manifest.get("schema", {})
    if schema.get("expected_table_count") != len(_expected_tables()):
        raise BackupError("Backup manifest schema does not match the current Django models.")
    if (
        migration_count != schema.get("applied_migration_count")
        or migrations != schema.get("applied_migrations")
    ):
        raise BackupError("Backup migration state does not match its manifest.")
    return manifest


def create_backup(source: Path, destination: Path, name: str | None = None) -> Path:
    """Create and verify an atomic online SQLite backup bundle."""
    source = Path(source).expanduser()
    destination = Path(destination).expanduser()
    if source.is_symlink() or not source.is_file():
        raise BackupError("Configured SQLite database does not exist or is not a regular file.")
    if destination.is_symlink() or not destination.is_dir():
        raise BackupError("Backup destination must be an existing directory.")
    if not os.access(destination, os.W_OK | os.X_OK):
        raise BackupError("Backup destination is not writable.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    bundle_name = name or f"meetinghouse-{stamp}"
    if Path(bundle_name).name != bundle_name or bundle_name in (".", ".."):
        raise BackupError("Backup name must be a single directory name.")
    final_path = destination / bundle_name
    if final_path.exists() or final_path.is_symlink():
        raise BackupError("A backup with that name already exists; choose another name.")

    try:
        temporary = Path(tempfile.mkdtemp(prefix=".meetinghouse-backup-", dir=destination))
    except OSError as exc:
        raise BackupError("Could not create temporary output in the backup destination.") from exc
    try:
        database_path = temporary / DATABASE_FILENAME
        source_uri = f"file:{quote(str(source.resolve()))}?mode=ro"
        try:
            with closing(sqlite3.connect(source_uri, uri=True, timeout=30)) as source_connection:
                with closing(sqlite3.connect(database_path)) as target_connection:
                    source_connection.backup(target_connection, pages=256, sleep=0.05)
                    target_connection.commit()
        except sqlite3.Error as exc:
            raise BackupError("SQLite could not create a consistent online backup.") from exc

        migration_count, migrations = _inspect_database(database_path)
        checksum = sha256_file(database_path)
        manifest = {
            "format_version": FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "application": "Meetinghouse Technology",
            "repository_revision": _git_revision(),
            "database_engine": "sqlite3",
            "database_file": DATABASE_FILENAME,
            "database_size_bytes": database_path.stat().st_size,
            "sha256": checksum,
            "included_data_assets": [],
            "schema": {
                "expected_table_count": len(_expected_tables()),
                "applied_migration_count": migration_count,
                "applied_migrations": migrations,
            },
            "verification": {
                "result": "passed",
                "checks": ["nonempty", "sha256", "sqlite_integrity", "django_schema", "migration_state"],
            },
            "warnings": [
                "Secrets, deployment configuration, logs, and regenerable static files are intentionally excluded and must be provisioned separately."
            ],
        }
        (temporary / MANIFEST_FILENAME).write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.chmod(database_path, 0o600)
        os.chmod(temporary / MANIFEST_FILENAME, 0o600)
        verify_backup(temporary)
        os.rename(temporary, final_path)
        return final_path
    except Exception as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        if isinstance(exc, OSError):
            raise BackupError("Backup could not be finalized in the selected destination.") from exc
        raise


def restore_backup(bundle: Path, target: Path, live_database: Path) -> Path:
    """Restore a verified bundle into a brand-new isolated database path."""
    manifest = verify_backup(bundle)
    del manifest
    target = Path(target).expanduser()
    live_database = Path(live_database).expanduser()
    if target.resolve(strict=False) == live_database.resolve(strict=False):
        raise BackupError("Restore target is the active database; refusing to replace it.")
    if target.exists() or target.is_symlink():
        raise BackupError("Restore target already exists; existing databases are never overwritten.")
    parent = target.parent
    if parent.is_symlink() or not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        raise BackupError("Restore target parent must be an existing writable directory.")
    try:
        file_descriptor, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.restore-", dir=parent)
    except OSError as exc:
        raise BackupError("Could not create temporary output at the isolated restore destination.") from exc
    os.close(file_descriptor)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(Path(bundle) / DATABASE_FILENAME, temporary)
        os.chmod(temporary, 0o600)
        _inspect_database(temporary)
        # Hard-link finalization is atomic and fails if another process created the target.
        os.link(temporary, target)
        temporary.unlink()
        return target
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise BackupError("Restore could not be finalized; the requested target remains unchanged.") from exc
        raise
