from pathlib import Path
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.management.backup import BackupError, restore_backup


class Command(BaseCommand):
    help = "Restore a verified bundle into a new isolated SQLite database file."

    def add_arguments(self, parser):
        parser.add_argument("backup", help="Path to a verified backup bundle.")
        parser.add_argument("--target", required=True, help="New database file path in an isolated location.")
        parser.add_argument(
            "--confirm-isolated-target",
            action="store_true",
            help="Confirm that the new target is isolated and is not a live database.",
        )

    def handle(self, *args, **options):
        if os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings.development") != "config.settings.development":
            raise CommandError("Restore is supported only with development settings; production and training profiles are refused.")
        if not options["confirm_isolated_target"]:
            raise CommandError("Pass --confirm-isolated-target after confirming the target is isolated and disposable.")
        try:
            target = restore_backup(
                Path(options["backup"]),
                Path(options["target"]),
                Path(settings.DATABASES["default"]["NAME"]),
            )
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Backup restored to new isolated database: {target}"))
