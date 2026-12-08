# Meetinghouse Technology

A Django application for documenting and supporting technology used in a meetinghouse. Management, inventory, notifications, reporting, and Broadcast Logs require sign-in. Public training pages do not. The application includes guided inventory entry, room assessments, maintenance and lifecycle planning, compatibility records, operational notifications, reporting, and a read-only view of Broadcast controller logs.

> This is a local planning and documentation tool. It does not replace Church policy, FMG processes, or required authorization. Keep management endpoints off the public Internet; building public-network access is distinct from Internet access.

## What is implemented

- **Management dashboard** — building inventory mix, room assessment coverage, attention priorities, maintenance queues, lifecycle planning, compatibility indicators, and recent activity.
- **Building reports** — filtered and paginated inventory, room, maintenance, lifecycle, compatibility, and ownership reports with safe CSV export and print-friendly pages.
- **Broadcast Logs** — authenticated, read-only review of recent Meetinghouse Broadcast controller logs, with filters, event details, inferred sessions, and JSON export.
- **Technology inventory** — search by asset name or inventory number; filter by category and ownership; prepare individual or batch equipment label references.
- **Room workspace** — review room priorities, assigned equipment, assessment history, and follow-up needs; add equipment directly to a room.
- **Room assessments** — record dated, append-only condition snapshots for audio, video, network, printing, assistive listening, power, and overall room status.
- **Equipment wizard** — add or edit equipment through five guided steps: room or unassigned location, category, details, existing equipment connections, and review. Drafts are stored privately for the signed-in user and do not appear as inventory until confirmed.
- **Maintenance and lifecycle** — log inspections and repairs, schedule recurring checks, track and resolve follow-ups, review support and end-of-life dates, plan replacements, and export filtered reports.
- **Connections and compatibility** — map directional equipment connections and operational dependencies (including existing installed software or named external services), capture structured specifications and evidence, and review the impact of a proposed replacement without adding it to inventory.
- **Asset records** — view asset identity, location, status, connections, installed software, camera presets, and notes.
- **Administration** — Django admin at `/admin/` for managing records.
- **Training** — public guide browsing plus authenticated guide authoring, review, revision history, and publication. The current development database has no guide records yet, so public content appears after guides are authored and published.

The application remains an early POC. The Broadcast Logs page reads the separate controller's current rotating text logs; it does not provide controller actions or authoritative component health. See [docs/BROADCAST_LOGS.md](docs/BROADCAST_LOGS.md) for its source format and setup, [docs/INVENTORY.md](docs/INVENTORY.md) for inventory guidance, and [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) for the current feature, database, and verification snapshot.

The management layout adapts to phones with a three-column navigation grid and touch-sized links. Long tables remain horizontally scrollable, and filter forms stack into one column on narrow screens.

## Who can access each part

The management and training areas have different access requirements:

| Area | Sign-in | Intended network availability |
| --- | --- | --- |
| Management dashboard (`/`), inventory (`/inventory/`), notifications, reports, Broadcast Logs (`/management/broadcast-logs/`), and Django administration (`/admin/`) | **Sign-in required.** These pages are for authorized technology administrators. | Available to administrators on both the public and private building networks, with the private network as the primary access route. |
| Training (`/training/`) | **No sign-in required.** Anyone who needs operating instructions should be able to open them directly. | Available on both networks, with the public network as the primary access route. |

Here, “public network” means the building's public network; it does not mean the public Internet. These are the intended access goals. The normal development site runs locally with both areas. The management deployment includes authenticated management areas and the no-login training page. The separate training deployment routes only to training and omits management, login, and administration URLs and links. Network routing and production deployment still need to be configured. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Run locally with Docker

### Requirements

- Docker Engine
- Docker Compose plugin

### Setup

1. Copy `.env.example` to `.env`.
2. Set `DJANGO_SECRET_KEY` in `.env` to a unique random secret. Do not commit `.env`.
3. Create the default backup directory outside the repository:

   ```sh
   mkdir -p ../meetinghouse-backups
   ```

   If you set `MEETINGHOUSE_BACKUP_PATH` in `.env`, create that protected
   directory instead.

4. Start the development server:

   ```sh
   docker compose up --build -d
   ```

5. Check the migration state and Django configuration:

   ```sh
   sudo docker compose exec web python manage.py showmigrations
   sudo docker compose exec web python manage.py makemigrations --check --dry-run
   sudo docker compose exec web python manage.py check
   ```

   The checked-in inventory migrations run through `0008`; notifications and
   training each have their own initial migration. Broadcast Logs adds no
   database models. `makemigrations --check --dry-run` should report no changes
   unless you intentionally changed a model. When a model change is intended,
   create and review its migration before applying it.

6. Apply outstanding migrations and create an administrator only for a new database:

   ```sh
   sudo docker compose exec web python manage.py migrate
   sudo docker compose exec web python manage.py createsuperuser
   ```

7. Visit the parts of the site:

   - <http://127.0.0.1:8000/> — management dashboard; sign in with the administrator account.
   - <http://127.0.0.1:8000/inventory/> — equipment inventory; sign-in required.
   - <http://127.0.0.1:8000/admin/> — Django administration; sign-in required.
   - <http://127.0.0.1:8000/training/> — training page; **no sign-in required**.

To start the system again after stopping it, run `docker compose up -d` from the repository root. To stop it, run `docker compose down`; this retains the development database volume.

The development Compose file mounts `../meetinghouse-broadcast/logs` read-only
at `/broadcast-logs` for the signed-in Broadcast Logs page. The training-only
Compose profile does not mount those logs and does not register management
routes.

By default the site binds to localhost on port `8000`. Change `WEB_PORT` in `.env` to use another local port.

### Branding

The shared management and training templates use a configurable logo. The
provided Church logo is installed locally at `static/branding/site-logo.png`
and is ignored by Git. `BRAND_LOGO_URL` in `.env` and `.env.training` can point
to a different image; if the image cannot load, the app shows its `MT` fallback.
For Docker deployments, the logo must be present in the build context when the
image is built. See [static/branding/README.md](static/branding/README.md).

### Preview the training-only profile

This profile uses separate URL routing and displays no management or login navigation. Preview it locally with:

```sh
cp .env.training.example .env.training
# Set DJANGO_SECRET_KEY to a unique random secret in .env.training.
docker compose --env-file .env.training -f compose.training.yaml up --build -d
```

Open <http://127.0.0.1:8081/training/>. The root address redirects to training. This deployment profile does not share the management database volume. Stop it with `docker compose --env-file .env.training -f compose.training.yaml down`.

The training-only URL configuration serves only training routes; management, inventory, login, logout, and Django admin routes are not registered. The management production profile remains separate. Before deployment, configure each profile's allowed host names, TLS termination, and network bindings for the approved building network setup.

To publish editor-managed guides to a separate training-only deployment, first
apply migrations and provision the editor group on the management deployment:

```sh
sudo docker compose exec web python manage.py migrate
sudo docker compose exec web python manage.py setup_training_permissions
```

After an authorized publisher has published guides, export and transfer the
public catalog to the training host, then import it there:

```sh
sudo docker compose exec web python manage.py export_training_catalog
sudo docker compose cp web:/app/data/training-catalog.json ./training-catalog.json
# Securely transfer training-catalog.json to the training host.
sudo docker compose -f compose.training.yaml cp ./training-catalog.json training:/app/data/training-catalog.json
sudo docker compose -f compose.training.yaml exec training python manage.py migrate
sudo docker compose -f compose.training.yaml exec training python manage.py import_training_catalog
sudo docker compose -f compose.training.yaml restart training
```

See [docs/TRAINING.md](docs/TRAINING.md) for the review workflow, permissions,
catalog transfer, authoring safety, and deployment details.

The training-only profile hides management sign-in by default. To show a link
from a training deployment intended for private-network use, set both
`SHOW_MANAGEMENT_LINK=1` and `MANAGEMENT_LOGIN_URL` to the private management
login address in that deployment's environment file. The link is navigation
only; management remains protected by the separate deployment and sign-in.

### Common commands

```sh
# Follow application logs
docker compose logs -f web

# Run the Django test suite
docker compose exec web python manage.py test

# Stop containers (database volume is retained)
docker compose down
```

The development database is stored in the named Docker volume `meetinghouse_data`. `docker compose down -v` deletes that volume and its database.

Management backups use a separate persistent destination outside the source
tree. See [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md) for backup,
verification, isolated restore, training-catalog recovery, and retention
instructions.

## Local Python setup (optional)

With Python 3.12 or compatible installed, create and activate a virtual environment, install dependencies, and use the development settings:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py createsuperuser
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py runserver
```

## Project map

```text
apps/                  Django management, inventory, notifications, and training apps
config/                Project URLs and environment settings
templates/             HTML templates
static/css/site.css    Shared application styles
docs/                  Architecture, development, deployment, policy, and inventory notes
```

## Data and security

- Development uses SQLite. Docker stores the database in a persistent named volume.
- Keep secrets, credentials, personal information, and sensitive network details out of the repository and inventory.
- Record ownership as unknown until verified. Equipment location alone does not establish ownership.
- Clerk computers are outside this project's inventory scope.
- Do not change managed network infrastructure without the required authorization.
- Keep the management deployment off the public Internet. Building public-network access is distinct from Internet access.
- Deploy public-network training with the separate training-only profile; do not include management routes or its database.

Read [docs/CHURCH_POLICY.md](docs/CHURCH_POLICY.md), [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md), and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) before making operational or deployment changes. For the current feature inventory and verification limits, see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).
