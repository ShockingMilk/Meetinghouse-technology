from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.management.backup import BackupError, create_backup


class Command(BaseCommand):
    help = "Create and verify an online SQLite backup bundle."

    def add_arguments(self, parser):
        parser.add_argument(
            "--destination",
            default=getattr(settings, "MEETINGHOUSE_BACKUP_DIR", "/backups"),
            help="Existing protected directory where the bundle will be created.",
        )
        parser.add_argument("--name", help="Optional unique bundle directory name.")

    def handle(self, *args, **options):
        try:
            bundle = create_backup(
                Path(settings.DATABASES["default"]["NAME"]),
                Path(options["destination"]),
                options["name"],
            )
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Verified backup created: {bundle}"))
