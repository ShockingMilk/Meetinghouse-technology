# Project Status and Handoff

Inspection date: December 7, 2026.

## Repository and application shape

The workspace is the `meetinghouse-technology` Django repository. The website
code is separate from the sibling `meetinghouse-broadcast` repository. The
working tree is not clean: it contains prior P1.1 production-security and UI
changes plus the P1.2 backup/restore work. Preserve all of those local changes.

The shared Django project is organized as follows:

- `apps.management`: authenticated building overview, dashboard summaries,
  reports, and the Broadcast Logs reader/view.
- `apps.inventory`: assets, rooms, append-only assessments, guided asset
  drafts, maintenance, lifecycle fields, equipment links/dependencies,
  compatibility reviews, camera presets, and documented video workflows.
- `apps.notifications`: operational notification models and workflows. It is
  installed in development and management production settings, not in the
  public training settings.
- `apps.training`: public guides and category browsing, plus authenticated
  authoring, review, revision, and publishing tools in the management profile.
- `config.training_urls`: training-only URL configuration; management,
  inventory, login, notifications, and admin paths are not registered there.
- `templates/base.html` and `static/css/site.css`: shared shell and styles.

Management views use login protection. Training readership does not require an
account. The management and public training profiles use separate URL
configurations and database volumes. The intended building-network split is
documented in [DEPLOYMENT.md](DEPLOYMENT.md).

## Feature inventory

The repository contains working code and tests for:

- Dashboard summaries and filtered reports with paginated HTML and CSV export.
- Searchable inventory, asset detail, identification labels, and guided
  multi-step asset entry/editing.
- Room records and append-only, scoped room assessments.
- Equipment connections and dependencies, compatibility evidence, and
  replacement-impact review.
- Maintenance records and inspection schedules, follow-ups, lifecycle
  reporting, and replacement planning.
- Camera presets and documented broadcast workflows stored with equipment.
- Operational notifications and public-safe training catalog publishing.
- Operator-run SQLite backup, manifest verification, and isolated restore
  workflows; see [BACKUP_RESTORE.md](BACKUP_RESTORE.md).
- The new read-only Broadcast Logs page, which reads the existing controller
  text logs and does not control the broadcast host.

This feature list describes repository code; it does not assert a live
deployment or successful current database state.

## Database and migrations

The repository includes inventory migrations `0001_initial.py` through
`0008_repair_roomassessment_scope_columns.py`, training migration `0001`, and
notifications migration `0001`. The management app has no model migration.
Broadcast Logs adds no database model or migration.

Development Compose stores its database in the named Docker volume
`meetinghouse_data`; no workspace-local database file is used. The counts
below are from the earlier read-only December 1 inspection; P1.2 tests used
separate disposable databases and did not alter this volume:

| Record | Count |
| --- | ---: |
| Users | 1 |
| Assets | 11 |
| Rooms | 14 |
| Room assessments | 0 |
| Maintenance records / schedules | 0 / 0 |
| Asset connections / dependencies | 0 / 0 |
| Training categories / guides | 10 / 0 |
| Operational notifications | 0 |

All migrations for `admin`, `auth`, `contenttypes`, `inventory` 0001–0008,
`notifications` 0001, `sessions`, and `training` 0001 are applied. The migration
plan has no pending operations, and `makemigrations --check --dry-run` reports
no model changes. Run these commands to inspect the database later:

```sh
sudo docker compose exec web python manage.py showmigrations
sudo docker compose exec web python manage.py makemigrations --check --dry-run
sudo docker compose exec web python manage.py migrate --plan
```

## Test status and known issues

The project has focused test modules under inventory, management,
notifications, and training. The two room-assessment cases previously called
out in the handoff remain in the suite and pass. The assessment form defaults
to the full scope and requires follow-up notes with the message “Enter the
action needed.”

On December 7, 2026, the full Django test suite passed all 216 tests. The 13
focused backup/recovery tests include a disposable end-to-end restore with
representative records across inventory, assessments, maintenance,
compatibility, training publication history, and notifications. The
restored database passed `check`, `makemigrations --check --dry-run`, and
`migrate --plan` under an isolated `DJANGO_DB_PATH`. Standalone checks reported
no system issues, no model changes, and no pending migrations. Compose
configuration validation and `git diff --check` passed. Tests emit a
non-failing development warning that `/app/staticfiles/` is not present.
No production database or deployment was accessed.

```sh
sudo docker compose exec web python manage.py check
sudo docker compose exec web python manage.py test
```

## Current Broadcast integration limitation

The Broadcast project currently writes rotating text logs such as
`broadcast.log`; it does not write the JSONL events or `session.json` described
in the handoff brief. The dashboard parses the actual logger format, infers
session windows from lifecycle messages, and labels component health Unknown
when no activity evidence exists. Details and JSON exports contain sanitized
text records, not nonexistent structured metadata. See
[BROADCAST_LOGS.md](BROADCAST_LOGS.md) for the mount and operational limits.

## UI consistency

The signed-in sidebar uses consistent line icons selected for each destination.
Its order is Overview, Inventory, Notifications, Maintenance, Rooms,
Compatibility, Reports, Broadcast Logs, and Training. Training stays last. On
phones, links appear in a three-column grid with touch-sized targets and a
visible sign-out action. Notification queue headings and empty states have
their own spacing inside the full-width table panel.
