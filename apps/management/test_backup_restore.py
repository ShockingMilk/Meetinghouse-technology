import json
import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command, CommandError
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.inventory.models import (
    Asset,
    AssetConnection,
    MaintenanceRecord,
    Room,
    RoomAssessment,
)
from apps.management.backup import BackupError, create_backup, restore_backup, verify_backup
from apps.notifications.models import Notification, NotificationEvent
from apps.training.models import TrainingCategory, TrainingGuide
from apps.training.services import publish_guide


class BackupRestoreTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.destination = self.root / "backups"
        self.destination.mkdir()
        self.user = get_user_model().objects.create_user("backup-operator", password="unused-test-password")
        self.room = Room.objects.create(name="Cultural Hall", room_number="101")
        self.asset = Asset.objects.create(
            inventory_number="MT-0042",
            name="Audio mixer",
            room=self.room,
        )
        self.second_asset = Asset.objects.create(
            inventory_number="MT-0043",
            name="Powered speaker",
            room=self.room,
        )
        self.assessment = RoomAssessment.objects.create(
            room=self.room,
            assessed_by="Backup demonstration",
            overall_status="working",
        )
        self.maintenance = MaintenanceRecord.objects.create(
            asset=self.asset,
            performed_at=timezone.now(),
            performed_by="Backup demonstration",
            maintenance_type="inspection",
            description="Checked mixer operation.",
            action_taken="Completed operational check.",
        )
        self.connection_record = AssetConnection.objects.create(
            source=self.asset,
            destination=self.second_asset,
            connection_type="audio",
            connection_medium="xlr",
            compatibility="verified",
        )
        self.category = TrainingCategory.objects.create(
            name="Audio systems", slug="backup-audio-systems"
        )
        self.guide = TrainingGuide.objects.create(
            title="Backup demonstration guide",
            slug="backup-demonstration-guide",
            category=self.category,
            content_markdown="Check the audio system.",
            author=self.user,
            last_editor=self.user,
            status=TrainingGuide.PublicationStatus.IN_REVIEW,
            review_date=timezone.localdate(),
            reviewer=self.user,
        )
        self.revision = publish_guide(self.guide, editor=self.user)
        content_type = ContentType.objects.get_for_model(Asset)
        self.notification = Notification.objects.create(
            title="Backup demonstration issue",
            description="A representative notification record.",
            category="asset_offline",
            source_content_type=content_type,
            source_object_id=str(self.asset.pk),
            asset=self.asset,
            source_summary=self.asset.name,
            deduplication_key="backup-demonstration-notification",
        )
        self.notification_event = NotificationEvent.objects.create(
            notification=self.notification,
            event_type="created",
            description="Created for backup recovery validation.",
            actor=self.user,
        )
        self.source_database = self.root / "source.sqlite3"
        self.source_database.write_bytes(connection.connection.serialize())
        self.open_source_connection = sqlite3.connect(self.source_database)

    def tearDown(self):
        self.open_source_connection.close()
        self.temp.cleanup()

    def backup(self, name="known-good"):
        return create_backup(
            self.source_database, self.destination, name
        )

    def test_creates_verified_online_backup_of_populated_database_in_use(self):
        # The Django connection remains open while SQLite's online backup API runs.
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM inventory_asset")
            self.assertEqual(cursor.fetchone()[0], 2)
            bundle = self.backup()
        manifest = verify_backup(bundle)
        self.assertEqual(manifest["verification"]["result"], "passed")
        self.assertEqual(manifest["database_engine"], "sqlite3")
        self.assertTrue((bundle / "database.sqlite3").is_file())
        self.assertFalse(bundle.resolve().is_relative_to(Path(settings.BASE_DIR).resolve()))
        self.assertEqual(Asset.objects.count(), 2)

    def test_missing_source_and_bad_destination_fail_without_final_bundle(self):
        with self.assertRaises(BackupError):
            create_backup(self.root / "missing.sqlite3", self.destination)
        with self.assertRaises(BackupError):
            create_backup(self.source_database, self.root / "not-a-directory")
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_unwritable_destination_fails_without_a_partial_bundle(self):
        with patch("apps.management.backup.os.access", return_value=False):
            with self.assertRaisesRegex(BackupError, "not writable"):
                self.backup()
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_name_collision_is_refused(self):
        self.backup()
        with self.assertRaises(BackupError):
            self.backup()

    def test_management_backup_and_verify_commands(self):
        output = StringIO()
        with patch(
            "apps.management.management.commands.backup_database.settings.DATABASES",
            {"default": {"NAME": str(self.source_database)}},
        ):
            call_command(
                "backup_database",
                destination=str(self.destination),
                name="operator-command",
                stdout=output,
            )
        bundle = self.destination / "operator-command"
        self.assertTrue(bundle.is_dir())
        self.assertIn("Verified backup created", output.getvalue())
        verified_output = StringIO()
        call_command("verify_database_backup", str(bundle), stdout=verified_output)
        self.assertIn("Backup verified", verified_output.getvalue())

    def test_failed_verification_removes_temporary_backup(self):
        with patch("apps.management.backup._inspect_database", side_effect=BackupError("injected failure")):
            with self.assertRaises(BackupError):
                self.backup()
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_manifest_checksum_size_and_missing_manifest_are_checked(self):
        bundle = self.backup()
        database = bundle / "database.sqlite3"
        database.write_bytes(database.read_bytes() + b"corruption")
        with self.assertRaisesRegex(BackupError, "size"):
            verify_backup(bundle)

        clean = self.backup("second")
        manifest_path = clean / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["sha256"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "checksum"):
            verify_backup(clean)
        manifest_path.unlink()
        with self.assertRaisesRegex(BackupError, "manifest"):
            verify_backup(clean)

    def test_corrupt_sqlite_and_missing_expected_schema_are_rejected(self):
        corrupt = self.destination / "corrupt"
        corrupt.mkdir()
        (corrupt / "database.sqlite3").write_bytes(b"not sqlite")
        (corrupt / "manifest.json").write_text(json.dumps({
            "format_version": 1,
            "database_file": "database.sqlite3",
            "database_size_bytes": 9,
            "sha256": "ignored",
            "verification": {"result": "passed"},
        }))
        with self.assertRaises(BackupError):
            verify_backup(corrupt)

        missing_schema = self.root / "empty.sqlite3"
        with sqlite3.connect(missing_schema) as database:
            database.execute("CREATE TABLE django_migrations (app text, name text, applied text)")
            database.execute("INSERT INTO django_migrations VALUES ('auth', 'initial', 'now')")
        with self.assertRaisesRegex(BackupError, "expected Django tables"):
            from apps.management.backup import _inspect_database
            _inspect_database(missing_schema)

    def test_sqlite_integrity_error_is_detected_even_with_updated_manifest_hash(self):
        bundle = self.backup()
        database_path = bundle / "database.sqlite3"
        database_path.write_bytes(b"broken sqlite database")
        manifest_path = bundle / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["database_size_bytes"] = database_path.stat().st_size
        manifest["sha256"] = hashlib.sha256(database_path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(BackupError, "SQLite"):
            verify_backup(bundle)

    def test_restore_recovers_related_records_and_protects_live_or_existing_targets(self):
        bundle = self.destination / "full-recovery-demo"
        with patch(
            "apps.management.management.commands.backup_database.settings.DATABASES",
            {"default": {"NAME": str(self.source_database)}},
        ):
            call_command(
                "backup_database",
                destination=str(self.destination),
                name=bundle.name,
                stdout=StringIO(),
            )
        call_command("verify_database_backup", str(bundle), stdout=StringIO())
        target = self.root / "isolated" / "restored.sqlite3"
        target.parent.mkdir()
        with patch.dict("os.environ", {"DJANGO_SETTINGS_MODULE": "config.settings.development"}):
            call_command(
                "restore_database_backup",
                str(bundle),
                target=str(target),
                confirm_isolated_target=True,
                stdout=StringIO(),
            )
        restored = target
        self.assertEqual(restored, target)
        with sqlite3.connect(target) as database:
            asset = database.execute(
                "SELECT inventory_number, room_id FROM inventory_asset WHERE inventory_number = ?",
                [self.asset.inventory_number],
            ).fetchone()
            room = database.execute(
                "SELECT name FROM inventory_room WHERE id = ?", [asset[1]]
            ).fetchone()
            self.assertEqual(asset[0], "MT-0042")
            self.assertEqual(room[0], "Cultural Hall")
            self.assertEqual(database.execute("SELECT COUNT(*) FROM auth_user").fetchone()[0], 1)
            self.assertEqual(database.execute("SELECT COUNT(*) FROM inventory_roomassessment").fetchone()[0], 1)
            self.assertEqual(database.execute("SELECT COUNT(*) FROM inventory_maintenancerecord").fetchone()[0], 1)
            self.assertEqual(database.execute("SELECT COUNT(*) FROM inventory_assetconnection").fetchone()[0], 1)
            self.assertEqual(database.execute("SELECT COUNT(*) FROM training_trainingguiderevision").fetchone()[0], 1)
            self.assertEqual(database.execute("SELECT COUNT(*) FROM notifications_notificationevent").fetchone()[0], 1)
        isolated_env = os.environ.copy()
        isolated_env["DJANGO_SETTINGS_MODULE"] = "config.settings.development"
        isolated_env["DJANGO_DB_PATH"] = str(target)
        manage_py = str(Path(settings.BASE_DIR) / "manage.py")
        for args in (
            ["check"],
            ["makemigrations", "--check", "--dry-run"],
            ["migrate", "--plan"],
        ):
            subprocess.run(
                [sys.executable, manage_py, *args],
                check=True,
                capture_output=True,
                text=True,
                env=isolated_env,
            )
        with self.assertRaisesRegex(BackupError, "already exists"):
            restore_backup(bundle, target, self.source_database)
        protected = self.root / "protected.sqlite3"
        protected.write_bytes(b"existing data")
        with self.assertRaisesRegex(BackupError, "already exists"):
            restore_backup(bundle, protected, self.source_database)
        self.assertEqual(protected.read_bytes(), b"existing data")
        with self.assertRaisesRegex(BackupError, "active database"):
            restore_backup(bundle, self.source_database, self.source_database)

    def test_invalid_checksum_prevents_restore_and_target_is_untouched(self):
        bundle = self.backup()
        manifest_path = bundle / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["sha256"] = "bad"
        manifest_path.write_text(json.dumps(manifest))
        target = self.root / "never-created.sqlite3"
        with self.assertRaisesRegex(BackupError, "checksum"):
            restore_backup(bundle, target, self.source_database)
        self.assertFalse(target.exists())

    @override_settings(MEETINGHOUSE_BACKUP_DIR="/backups")
    def test_default_backup_destination_is_outside_the_repository(self):
        self.assertFalse(Path(settings.MEETINGHOUSE_BACKUP_DIR).resolve().is_relative_to(Path(settings.BASE_DIR).resolve()))

    def test_restore_management_command_requires_isolated_confirmation_and_dev_profile(self):
        bundle = self.backup()
        with self.assertRaises(CommandError):
            call_command("restore_database_backup", str(bundle), target=str(self.root / "restore.sqlite3"))
        with patch.dict("os.environ", {"DJANGO_SETTINGS_MODULE": "config.settings.production"}):
            with self.assertRaises(CommandError):
                call_command(
                    "restore_database_backup",
                    str(bundle),
                    target=str(self.root / "restore.sqlite3"),
                    confirm_isolated_target=True,
                )
