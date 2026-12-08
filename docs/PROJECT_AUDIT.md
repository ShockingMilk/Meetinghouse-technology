# Project Audit and Completion Roadmap

**Audit date:** December 3, 2026  
**Repository:** `meetinghouse-technology`, branch `master`, commit `085d6b1`  
**Scope:** Repository, current development container/database, tests, configuration, and documentation. No application behavior or data was changed.

## Executive summary

The current checkout is substantially further along than the historical baseline described in the assignment. It is a server-rendered Django application with inventory, room assessments, maintenance/lifecycle, equipment relationships, public training publication, operational notifications, reports, and a read-only Broadcast Logs page. The Broadcast Logs page is already implemented and has tests; it is not merely planned. It reads the separate Broadcast application's rotating text logs, and it does not control OBS, Zoom, broadcast sessions, or the monitoring service.

The development quality baseline is clean: Django checks pass, all 186 tests pass, no model migration is pending, and every listed migration is applied. The test run reports a non-failing missing `/app/staticfiles/` directory warning. Production settings need security hardening before the management service is exposed beyond localhost: the deployment check reports that TLS redirects and secure cookies are not enabled by default, and the base settings silently fall back to a known development secret if `DJANGO_SECRET_KEY` is omitted. No training guides, room assessments, maintenance records/schedules, equipment relationships, or operational notifications currently exist in the development database, so the code is much more exercised than the actual operational dataset.

The next assignment should harden and verify the production security boundary, including a confirmed TLS termination design, required secret configuration, secure cookies, and a deployment check with real deployment-like settings. Do not enable HSTS until HTTPS is confirmed end-to-end for the intended host.

### P1.1 follow-up

The P1.1 implementation now rejects missing/weak production secrets, requires explicit hosts, secures production cookies, and gates redirect/proxy/HSTS settings. The application code is hardened, but production is still **not deployment-ready**: the repository has no confirmed TLS endpoint, and the default deployment check correctly retains HTTPS/HSTS warnings. See [DEPLOYMENT.md](DEPLOYMENT.md) and the P1.1 tests for the current settings contract.

Post-change verification: 203 tests pass; development and production Django
checks pass; migration checks are clean. The default production `check --deploy`
reports only W004 (HSTS off) and W008 (HTTPS redirect off), both intentionally
conditional on the unresolved TLS setup. Development CSS returns HTTP 200 from
the source mount; a rebuilt production image contains and serves collected CSS.

## 1. Repository overview

The checkout is clean at the audited commit. The project is organized into:

- `config/`: shared settings, development/management/training profiles, and separate URL configurations.
- `apps/inventory/`: asset and room records, assessments, guided drafts, maintenance, lifecycle, connections, dependencies, specifications, replacement reviews, software, camera presets, and video workflows. Models are split under `models/`; domain calculations live under `services/`.
- `apps/management/`: authenticated dashboard, reporting, and Broadcast Logs parsing/filtering/export.
- `apps/notifications/`: notification records, event/note/revision history, query-time dashboard summaries, and workflow actions. This app is installed in management/development settings and excluded from training settings.
- `apps/training/`: guide/category records, authoring/review/publishing, immutable publication snapshots, safe Markdown rendering, and explicit JSON catalog import/export commands.
- `templates/`, `static/css/site.css`, `static/js/`: Django templates, shared styling, and small JavaScript helpers. The UI does not use a separate frontend framework.
- `compose*.yaml`, `Dockerfile`, `deploy/nginx/`: development, management, and training container profiles.
- `docs/`: architecture, operations, policy, user workflow, and project status documentation.

The application uses Django's built-in user model and server-rendered forms. There is no API framework, uploaded user media workflow, or custom frontend build step. No `.github` CI workflow, `pyproject.toml`, `tox.ini`, `setup.cfg`, or configured linter/formatter was found. `requirements.txt` declares Django 5.2–5.x, Gunicorn, WhiteNoise, Markdown, and nh3.

## 2. Feature-status matrix

“Complete” here means the core application workflow has implementation and meaningful automated coverage. It does not mean it has been manually accepted on the target building network or populated with real operational data.

| Area | Status | Evidence and remaining limits |
| --- | --- | --- |
| A. Application foundation | **Partial** | Settings profiles, shared templates, authentication, permission decorators, responsive CSS, focus-visible styling, and URL separation exist. P1.1 now hardens production secrets and cookies; HTTPS termination remains unresolved, and no custom error pages or automated browser/accessibility checks were found. See `config/settings/`, `config/urls.py`, `config/training_urls.py`, `templates/base.html`, and `static/css/site.css`. |
| B. Inventory and equipment | **Partial** | Search/filter, detail pages, labels, authenticated five-step create/edit wizard, user-owned drafts, room association, and inventory tests exist. A general audit history of changes to asset fields is not present; maintenance history is separate. Structured specifications/dependencies coexist with legacy free-text fields. See `apps/inventory/views.py`, `guided_views.py`, `models/assets.py`, `models/asset_draft.py`, and `tests/`. |
| C. Rooms and assessments | **Complete (core workflow)** | Room list/detail, equipment links, dated append-only assessments, history, validation, dashboard coverage, and report paths have tests. Saved assessments are read-only and cannot be deleted in Django admin. Development currently has 14 rooms but 0 assessments. See `models/room_assessment.py`, `services/assessments.py`, `tests/test_room_assessments.py`, and `admin.py`. |
| D. Maintenance and lifecycle | **Complete (core workflow)** | Maintenance records, schedules, due-state calculations at request time, follow-ups, lifecycle warnings, replacement planning, and CSV/report paths have focused coverage. No scheduler or background task system is required or present. Current development data has 0 maintenance records and 0 schedules. See `models/maintenance.py`, `services/maintenance.py`, `services/lifecycle.py`, and `tests/test_maintenance_lifecycle.py`. |
| E. Equipment relationships and compatibility | **Partial** | Connections, dependencies, structured specifications, dated verification, replacement reviews, camera presets, and video workflows have forms/services/tests. Operational records are empty in the development database; therefore real equipment-path conclusions and cross-feature behavior remain unverified with building data. See `models/connection.py`, `models/relationships.py`, `relationship_views.py`, and relationship/video tests. |
| F. Training and documentation | **Partial** | Public category/guide pages, search, permission-protected authoring/review/publishing, revision snapshots, sanitized Markdown, and catalog transfer commands exist. The current database has 10 categories and 0 guides, so the practical public training experience has no content until approved guides are authored and published. See `apps/training/`, `docs/TRAINING.md`, and `tests.py`. |
| G. Operational notifications | **Partial** | Authenticated listing/detail, filters, acknowledge, assign, snooze/unsnooze, manual resolution, reopen, notes/revisions, and event history are implemented and tested. A repository search found no application service that creates or refreshes notifications from maintenance, assessment, lifecycle, or compatibility conditions. No automatic operational condition feed is wired in. Current notification count is 0. Keep this distinct from chronological technical logs. See `apps/notifications/` and `apps/management/services.py`. |
| H. Reports and dashboards | **Complete (core code paths)** | Dashboard summaries and report filters, pagination, CSV escaping/export, and print views are implemented and covered by management/inventory tests. Accuracy against a representative, populated building dataset and actual print/mobile rendering has not been manually validated. See `apps/management/services.py`, `reporting.py`, `templates/management/`, and `test_dashboard_reports.py`. |
| I. Broadcast Logs integration | **Partial; already implemented** | Authenticated, read-only log view with bounded file reads, filters, sanitized display/JSON export, inferred session groups, and focused tests exists in `apps/management/broadcast_logs.py` and `apps/management/views.py`. It parses current rotating text logs rather than the JSONL/session contract described in the handoff, and reports observed activity rather than authoritative component health. Development Compose mounts logs; production Compose does not, so production requires the documented read-only mount and environment setting. No controller or monitoring service is controlled by this project. |

### Current development database snapshot

Read-only aggregate counts from the running development container:

| Record | Count |
| --- | ---: |
| Users | 1 |
| Assets | 11 |
| Rooms | 14 |
| Room assessments | 0 |
| Maintenance records / schedules | 0 / 0 |
| Connections / dependencies | 0 / 0 |
| Training categories / guides | 10 / 0 |
| Notifications | 0 |

These are development data counts only and are not a claim about another deployment.

## 3. Architecture and data overview

- `Asset.inventory_number` is the physical identifier and is unique. An asset may reference a room; deleting the room sets the asset's room reference to null. Asset names are not unique.
- `RoomAssessment` references its room with `PROTECT`; saved assessments are historical, read-only in admin, and not deletable through that admin. Assessment comparisons are calculated from prior records rather than replacing them.
- `MaintenanceRecord` and `MaintenanceSchedule` protect their asset. Deleting a schedule sets the record's schedule link to null, preserving the completed record. Due dates are calculated when pages load; no Celery/Redis/background scheduler is present.
- `AssetConnection`, `AssetDependency`, software installations, video workflows, and compatibility records use protected references for equipment that they depend on. Constraint and service validation cover self-links, duplicate relationships, and dependency cycles.
- `AssetSpecification` is a structured alternative to the older free-text `Asset.specification`; `AssetDependency` similarly coexists with free-text `Asset.dependencies`. This is useful for gradual transition, but ownership of the canonical value should remain clear to avoid divergence. No destructive field removal is recommended without review of real records.
- Notifications keep a generic source reference, an optional protected asset reference, a deduplication key, and separate event/note/revision records. The generic foreign key is not a database-enforced foreign key to the source row; `source_summary` provides a readable snapshot if that row is removed. Source deletion/orphan behavior should be explicitly covered before relying on generic references for audit-critical records.
- Training publication copies content and related public-safe references into immutable revisions. Catalog export/import intentionally transfers published content to an independent training database rather than sharing the management database.
- Development and management deployments use SQLite in a Docker volume. The production Compose file configures three Gunicorn workers against one SQLite database file. This may be adequate for light use, but write contention and backup/restore behavior should be checked before wider concurrent use.
- The training URL configuration registers only the root redirect and public training routes. The training profile does not install notifications and uses its own database volume. The inventory app remains installed for relationships used by imported training records, but inventory/management routes are not registered.

Migration history ends at inventory `0008`, notifications `0001`, and training `0001`. No model changes or unapplied migrations were found in the active development database.

## 4. Quality baseline

Commands were run in the existing `web` Docker container, not against a production database:

| Command | Result |
| --- | --- |
| `docker compose exec web python manage.py check` | Passed: no issues. |
| `docker compose exec web python manage.py test` | Passed: 186 tests in 63.544 seconds. Django emitted a non-failing warning: `/app/staticfiles/` is absent in the development container. |
| `docker compose exec web python manage.py makemigrations --check --dry-run` | Passed: no changes detected. |
| `docker compose exec web python manage.py migrate --plan` | Passed: no planned migration operations. |
| `docker compose exec web python manage.py showmigrations` | All listed `admin`, `auth`, `contenttypes`, `inventory` 0001–0008, `notifications` 0001, `sessions`, and `training` 0001 migrations are applied. |
| Production `check --deploy` with audit-only environment values | Completed with warnings described below; the audit used a deliberately non-secret placeholder key, so the weak-key warning is not a measurement of the real deployment key. |
| Training-profile `check` with audit-only environment values | Passed: no issues. |

`python` is not installed on the host, and host `python3` has no Django package; Docker Compose was the documented environment and was available for the checks above. Tests use Django's isolated test database. No migration was applied to production or to the development database by the audit.

The repository has no configured static analyzer, formatter, or CI workflow to run. `git diff --check` was not applicable to source modifications because this audit does not change application files; the repository was clean at the start.

### Production deployment-check warnings

The production settings profile returned:

- `security.W004`: HSTS is disabled (`SECURE_HSTS_SECONDS=0`).
- `security.W008`: HTTPS redirect is disabled by default.
- `security.W009`: expected for the audit-only placeholder value. Separately, `config/settings/base.py` supplies a known development fallback when `DJANGO_SECRET_KEY` is missing, so production can start with an unsafe key instead of failing closed.
- `security.W012` and `security.W016`: session and CSRF cookies are not secure-only while SSL redirect is disabled.

`compose.production.yaml` provides an Nginx reverse proxy, but `deploy/nginx/default.conf` listens on plain HTTP and the published bind defaults to loopback. The runtime can therefore be safe for local development, but a host/network exposure requires a confirmed HTTPS termination and trusted-proxy design. Only enable secure redirects/cookies after that path is configured; enable HSTS only after confirming all intended access uses HTTPS. The target Church network routing is not verified by this audit.

## 5. Design, usability, and accessibility review

- The established design uses a shared management sidebar, page headings/breadcrumbs, cards/panels, filters, tables, status pills, and print styles. Keep these patterns; there is no technical case for replacing the templates or adding a frontend framework.
- The left navigation is ordered Overview, Inventory, Notifications, Maintenance, Rooms, Compatibility, Reports, Broadcast Logs, Training. CSS collapses it into a touch-oriented three-column grid on narrow screens. Tables have responsive overflow wrappers, and shared `:focus-visible` styling exists.
- Templates use semantic navigation labels, selected-page state, labels for form controls, and decorative SVGs hidden from assistive technology. This source review is not a WCAG conformance audit. Keyboard-only navigation, screen-reader behavior, contrast, zoom/reflow, and actual phone rendering were not manually tested.
- The notification queue and broadcast logs have dedicated empty/data states and responsive rules. No automated visual-regression or browser workflow test is configured.
- Shared styling has accumulated in a single large `static/css/site.css`. This is maintainable at current scale but increases cascade regression risk; future UI changes should remain component-scoped and be checked at narrow and wide sizes.
- The known staticfiles warning concerns the development container's `STATIC_ROOT`. The Docker image collects static assets during build, but the development bind mount omits the generated directory. Verify CSS/JS delivery in both development and built deployment images.
- Public training search and pages are implemented, but zero published guides means usability of the central training experience cannot yet be evaluated with real content.

## 6. Risk register

| Risk | Priority | Evidence / impact | Mitigation direction |
| --- | --- | --- | --- |
| Production management traffic is not yet configured for HTTPS | High, blocks network exposure | P1.1 now uses secure-only cookies and opt-in redirect/proxy trust; Nginx still has no TLS listener and default `check --deploy` reports W004/W008. | Confirm the approved network/TLS topology, then configure HTTPS and the trusted proxy flags. Keep management off the public Internet. |
| Production secret configuration | Mitigated in code; operator setup required | Production-derived settings now fail for missing, empty, placeholder, weak, or known development keys. A unique key still must be supplied through the untracked environment file. | Generate a distinct strong value for each production profile; keep it out of Git and verify no secret appears in logs. |
| Notifications are workflow-capable but not condition-fed | Medium/high | No source-record reconciliation/creation service was found; production notification queue can remain empty despite due work unless records are created elsewhere. | Decide the source-to-notification contract and idempotent, request-time refresh behavior; do not add a scheduler unless requirements change. |
| Public training has no published content | High for operator usefulness | Development has 10 categories and 0 guides. | Approve, author, review, and publish core audio/video/Zoom/printing/assistive-listening guides; test a real export/import round trip. |
| Asset changes have no general audit history | Medium | Maintenance/assessment history exists, but normal asset field edits are not represented as a before/after event history. | Decide which changes require attribution/history; add non-destructive event history only for those fields. |
| Backup copies are not encrypted or automatically moved off-host | High before production use | P1.2 now creates and verifies online SQLite bundles and restores them only into a new isolated development database. No encryption, off-host copy, or automated retention is provided. | Protect the destination, copy verified bundles to approved off-host storage, and test recovery on the intended host before relying on it. |
| Operational tables are empty and production uses SQLite with multiple workers | Medium | No current workflow data validates operational summaries; concurrent writes may encounter SQLite locking as usage grows. | Run acceptance with representative data and a few concurrent users; monitor lock errors before choosing any database migration. |
| Generic notification source references can outlive their source row | Medium | Generic foreign keys cannot enforce referential integrity on the target table. | Preserve snapshots and test deletion/orphan display; use explicit FKs for critical source types if their lifecycle requires it. |
| Broadcast log sanitization is best-effort and production mount is opt-in | Medium | Parser redacts common credential/address forms, but cannot guarantee every source log value is safe; production Compose has no log mount. | Keep logs read-only, exclude secrets at source, document redaction limits, and verify the production mount with sanitized fixture logs. |
| No CI/format/lint gate | Low/medium | No workflow or configured tooling was found. Regressions rely on local test execution. | Add a lightweight CI job after stabilizing project commands; keep Django checks and tests authoritative. |

## 7. Prioritized completion roadmap

### Priority 1 — Correctness, stability, and safe operation

#### P1.1 Secure the management production profile

- **Purpose/current state:** protect management credentials and fail safely; deployment settings currently default to HTTP-compatible cookies/redirects and a fallback secret.
- **Changes:** require a strong environment secret in production; agree on where TLS terminates; configure Django proxy trust only for a proxy that overwrites the forwarding header; enable HTTPS redirect and secure session/CSRF cookies after TLS works; set HSTS only for a confirmed HTTPS-only host. Update Nginx/environment/deployment instructions accordingly.
- **Dependencies/files:** approved host and certificate/network design; `config/settings/base.py`, `config/settings/production.py`, `compose.production.yaml`, `deploy/nginx/default.conf`, `.env.example`, `docs/DEPLOYMENT.md`.
- **Risks:** a bad proxy header or premature HSTS can lock out access; test in staging/localhost before production.
- **Tests/acceptance:** settings tests for missing/default secrets and HTTPS flags; `check --deploy` with deployment-like values has no unresolved security warnings; HTTP requests redirect only when expected; secure cookies are emitted over HTTPS; management remains unavailable from unapproved networks.

#### P1.2 Establish and verify backup/restore

- **Status:** implemented and tested on December 7, 2026.
- **Purpose/current state:** preserve application data and history with an operator-run SQLite workflow and prohibit accidental production restore.
- **Changes:** online SQLite snapshots, atomic verified bundles and manifests, checksum/integrity/schema checks, restore to a new isolated development database, dedicated development/production backup storage, and operator guidance. No scheduled retention or automatic deletion is included; secrets/configuration are provisioned separately.
- **Files:** `apps/management/backup.py`, `apps/management/management/commands/`, `apps/management/test_backup_restore.py`, Compose/settings files, `docs/BACKUP_RESTORE.md`, `docs/DEPLOYMENT.md`, and `README.md`.
- **Tests/acceptance:** full suite passed 216 tests; recovery tests populated and restored a disposable database with users, inventory/room relationships, assessment, maintenance, equipment connection, published training revision, and notification event history. The restored database passed Django checks and had no planned migrations. No production database was used.

### Priority 2 — Complete workflows already represented in the product

#### P2.1 Connect operational conditions to notifications

- **Purpose/current state:** the queue and workflow actions exist, but application code has no condition-to-notification creation/reconciliation path.
- **Changes:** define the initial sources (maintenance due/follow-up, lifecycle warnings, failed assets, room follow-up, compatibility review); implement bounded, idempotent request-time reconciliation or an explicitly invoked service, consistent with the no-background-scheduler constraint. Preserve acknowledgement, snooze, manual resolution, and event history semantics; link each notification to its source record.
- **Dependencies/files:** product rules for severity, deduplication, recurrence, and re-opening; `apps/notifications/services/`, `apps/management/services.py`, source domain services, `apps/notifications/tests.py`.
- **Risks:** duplicate records, stale alerts, or automatically resolving a manually managed issue. Keep technical log entries separate from action-required notifications.
- **Tests/acceptance:** repeated dashboard loads do not duplicate notifications/events; active source conditions appear with a link and stable dedupe key; clearing a source follows documented resolution rules; the notification queue remains authenticated; no scheduler/Redis/Celery is introduced.

#### P2.2 Decide and implement asset change history

- **Purpose/current state:** users can edit asset records, but there is no general attributed history of field changes; maintenance records are not a substitute.
- **Changes:** identify which fields require before/after history and actor attribution; add append-only history without changing current values or deleting existing data. If no operational need exists, explicitly defer rather than adding blanket versioning.
- **Dependencies/files:** retention/privacy requirements; `apps/inventory/models/assets.py`, guided edit flow, migrations, asset detail template, focused tests.
- **Risks:** history can preserve sensitive notes that users thought were removed; exclude credentials/network secrets and define retention/access.
- **Tests/acceptance:** changes capture actor/time/changed fields, create does not record a false edit, no-op edits create no event, and existing inventory/room/maintenance behavior remains intact.

#### P2.3 Publish an approved starter training catalog

- **Purpose/current state:** authoring and public delivery work, but no guide is published in the development database.
- **Changes:** obtain approved operating content, review for safe/public details, add concise task-based guides for audio, video/Zoom, printing, and assistive listening; associate approved equipment/rooms where helpful.
- **Dependencies/files:** content owner and approved instructions; training management UI, `docs/TRAINING.md`, catalog export/import commands.
- **Risks:** inaccurate operating steps or inclusion of credentials/private network data. Editorial review is required.
- **Tests/acceptance:** each guide has category, search terms, reviewer/date, published snapshot; exported catalog imports to a clean training database; anonymous readers can search/open guides without exposing drafts or management records; phone/keyboard review is performed.

### Priority 3 — Operational readiness and usability

#### P3.1 Run representative-data and device usability acceptance

- **Purpose/current state:** core test suite passes, but the development dataset has no assessments, maintenance, relationships, notifications, or guides, and no browser-based manual acceptance was performed.
- **Changes:** use non-sensitive representative records to verify dashboard counts, cross-links, filters/exports, room/asset workflows, and notification-to-source navigation; test phone and desktop with keyboard and screen reader.
- **Dependencies/files:** approved synthetic/test data and a browser/device checklist; relevant app templates, `static/css/site.css`, test fixtures, roadmap acceptance list.
- **Risks:** screenshots/fixtures could accidentally retain building-sensitive identifiers; use fake data.
- **Tests/acceptance:** manual acceptance covers empty, populated, long-text, and narrow-view cases; no horizontal page overflow beyond intentional table scrolling; links and focus order work; data matches known fixture totals.

#### P3.2 Clarify structured versus legacy equipment fields

- **Purpose/current state:** free-text specification/dependency fields coexist with normalized records.
- **Changes:** document when to use each; decide whether structured records supersede free text; if migration/retirement is later approved, provide a data-preserving conversion and avoid dropping source text without review.
- **Dependencies/files:** inventory conventions and real record review; `apps/inventory/models/assets.py`, relationship forms/templates, `docs/INVENTORY.md`.
- **Risks:** lossy parsing of narrative details or mistaken compatibility assumptions.
- **Tests/acceptance:** users see one clear place for new structured data; legacy notes remain readable; any conversion has before/after reconciliation and rollback path.

#### P3.3 Add a repeatable CI quality gate

- **Purpose/current state:** local test/check commands work but there is no CI workflow or configured lint/format command.
- **Changes:** add a small supported Python/Django job that installs requirements, runs `check`, `makemigrations --check --dry-run`, and the full tests; add style tooling only if the team wants an enforced convention.
- **Dependencies/files:** repository hosting and runner access; `.github/workflows/`, `requirements.txt`, test scripts.
- **Risks:** pinning a second dependency set can create drift; use the same supported dependency constraints as Docker.
- **Tests/acceptance:** a clean checkout passes the same commands locally and in CI; failures block merge; no secrets or production DB are required.

### Priority 4 — Future integration and additional capability

#### P4.1 Formalize the Broadcast monitoring data contract

- **Purpose/current state:** an authenticated dashboard already parses current rotating text logs, but the assignment's future structured JSONL/session integration is not implemented.
- **Changes:** coordinate a read-only, versioned event contract with the separate Broadcast/monitoring owners; only consume data that service intentionally publishes. Add production mount/permission wiring if text-log review is still desired. Keep session/control lifecycle and configuration in the Broadcast system.
- **Dependencies/files:** agreement from the separate system owners and a sample schema/log set; `apps/management/broadcast_logs.py`, `apps/management/views.py`, `compose.production.yaml`, `docs/BROADCAST_LOGS.md`.
- **Risks:** secret leakage, misleading inferred health, parser drift, or accidental coupling/control. No writes or control endpoints should be added.
- **Tests/acceptance:** bounded read-only access, versioned fixtures, redaction tests, stale/unavailable states, and permissions are tested; only report health values the source contract actually supports; training profile remains isolated.

## 8. Recommended next assignment

P1.2 is complete for the isolated, development-profile recovery workflow. The next independent code assignment is **P2.1 Connect operational conditions to notifications**, using the existing request-time/no-scheduler direction in the roadmap. Before network exposure, an operator must also confirm the TLS termination point, approved management bind address, hostname, and trusted proxy path; run `check --deploy` with those exact settings; verify secure cookies over HTTPS; and establish protected off-host backups and a retention owner. No production deployment or recovery was performed.

## Audit limits

This audit did not perform a manual browser session, phone/tablet test, screen-reader audit, production-network test, restore of a production or operational database, or examination of any production database. Recovery was demonstrated only with disposable test data. The production security check used an audit-only placeholder key; it was not a check of the configured deployment secret. The development database counts are not representative enough to validate live reporting or operational recommendations.
