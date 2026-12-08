# Development Guide

## Requirements

- Linux workstation.
- Visual Studio Code.
- Git.
- Docker Engine.
- Docker Compose plugin.
- Python 3.12 or compatible local interpreter (optional).

## Open the workspace

Open:

meetinghouse-technology.code-workspace

in Visual Studio Code.

Install the recommended extensions when prompted.

## Configure the environment

Copy:

.env.example

to:

.env

Change DJANGO_SECRET_KEY to a unique random value.

Do not commit .env.

Create the default backup directory outside the repository so it is owned by
the workstation user:

```sh
mkdir -p ../meetinghouse-backups
```

If `MEETINGHOUSE_BACKUP_PATH` is changed in `.env`, create that protected host
directory instead. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for operating
the backup, verification, and isolated restore commands.

## Start the development site

From the repository root:

docker compose up --build -d

Open:

<http://127.0.0.1:8000/>

## Create the initial administrator

docker compose exec web python manage.py createsuperuser

Do not use a shared or default password.

## Database setup

docker compose exec web python manage.py showmigrations
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py check
docker compose exec web python manage.py migrate

Create a migration only after an intentional model change. Review generated
migration files before applying them. The current inventory migration history
ends at `0008`; Broadcast Logs adds no models.

## Run tests

docker compose exec web python manage.py test

The development Compose setup mounts the sibling
`../meetinghouse-broadcast/logs` directory read-only at `/broadcast-logs`.
The management page reads the configured logs when `BROADCAST_LOG_DIR` points
to that path. It does not change the Broadcast controller. The training-only
profile does not receive this mount.

## View application logs

docker compose logs -f web

## Static files

The development Compose profile bind-mounts the repository over `/app`, which
hides the image's generated `/app/staticfiles/` directory. This causes the
non-failing WhiteNoise warning about the missing static root in development.
The mounted `static/` source remains discoverable by Django's development
static-file finder, and `/static/css/site.css` returns HTTP 200. The Docker
image collects static assets at build time without a repository bind mount;
the rebuilt production image contains the static root and serves the stylesheet
through WhiteNoise. Do not suppress the warning as a production fix.

## Stop the application

docker compose down

The named Docker volume is retained when the containers are stopped.

To delete the development database volume, use:

docker compose down -v

This deletes the volume and its database. Do not use that command
unless you intend to discard the local development data.
