from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.management.backup import BackupError, verify_backup


class Command(BaseCommand):
    help = "Verify a SQLite backup bundle and its manifest."

    def add_arguments(self, parser):
        parser.add_argument("backup", help="Path to the backup bundle directory.")

    def handle(self, *args, **options):
        try:
            manifest = verify_backup(Path(options["backup"]))
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                "Backup verified: "
                f"{manifest['created_at']} UTC, "
                f"{manifest['database_size_bytes']} bytes, "
                f"SHA-256 {manifest['sha256']}"
            )
        )
