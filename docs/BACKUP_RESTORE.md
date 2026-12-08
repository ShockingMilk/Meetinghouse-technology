# Backup and restore operations

This guide covers operator-run SQLite backups for the Meetinghouse Technology
management database. It does not back up a live production database to a
restore target, and it does not provide production restore automation.

## Recovery scope

The backup bundle contains a consistent SQLite snapshot of the configured
database. That database holds application records, relationships, users and
password hashes, Django migration state, inventory, assessments, maintenance,
compatibility, training drafts and publication revisions, notifications, and
their histories. Treat every database bundle as sensitive and keep its
destination access restricted. Passwords are stored by Django as hashes; the
bundle does not include plaintext passwords.

There are no `FileField` or `ImageField` uploads in the current models. The
public training catalog JSON is an export of the management database's
published guide records and revisions; recreate it after recovery with
`export_training_catalog`, then transfer/import it into the separate training
deployment. The training-only database is a rebuildable publication copy and
is not mounted into the management backup volume.

The bundle does not include `.env` files, Django secrets, passwords, private
keys, certificates, hostnames, trusted-proxy values, Docker configuration,
logs, Python caches, collected static files, container images, Git metadata,
or a host image. Static files are regenerated during image build. The
deployment and environment configuration must be provisioned separately.
Broadcast controller logs belong to the separate Broadcast project and are
outside this backup scope.

## Storage and permissions

Development Compose mounts `MEETINGHOUSE_BACKUP_PATH` at `/backups`; its
default is `../meetinghouse-backups`, outside this repository. Create it before
starting the Compose service so it has the workstation operator's ownership:

```sh
mkdir -p ../meetinghouse-backups
docker compose up -d
```

If the development containers were already running when this mount was added,
the `up -d` command applies the new mount; the database volume is retained.

Set `MEETINGHOUSE_BACKUP_PATH` in `.env` to use another protected host
directory. Do not point it into the application checkout. In the production
Compose profile, the default is a separate persistent Docker volume named
`meetinghouse_prod_backups`; setting `MEETINGHOUSE_BACKUP_PATH` to an approved
host path changes that mount. The production container runs as root in this
repository, so the volume and host directory must remain administrator-only.
Backup bundle directories and files are created with restrictive permissions
(directory `0700`; files `0600`). No backup volume is mounted into the public
training-only service.

The application command writes to `/backups` by default. An alternate
destination can be supplied, but it must already exist and be writable by the
container user. Keep at least one verified copy on storage separate from the
Docker host before relying on backups for disaster recovery. This tool does
not encrypt backup data or copy it off-host.

## Create and verify a backup

Run these commands from the repository root, using the management/development
Compose project. Creating a backup does not require stopping the application.
SQLite's online backup API provides a consistent snapshot while writes may
continue.

```sh
sudo docker compose exec web python manage.py backup_database
```

The command prints the verified bundle path, for example
`/backups/meetinghouse-20261207T120000000000Z`. You can specify an existing
destination and optional unique bundle name:

```sh
sudo docker compose exec web python manage.py backup_database \
  --destination /backups --name meetinghouse-before-maintenance
```

Each bundle contains `database.sqlite3` and `manifest.json`. The manifest
records format version, UTC creation time, repository revision when available,
engine, file size, SHA-256, expected model table count, applied migrations,
verification checks, and warnings. It contains no credentials or environment
configuration. The command publishes a bundle only after verification passes;
failed temporary output is removed.

To verify a bundle again, use its exact path:

```sh
sudo docker compose exec web python manage.py verify_database_backup \
  /backups/meetinghouse-before-maintenance
```

Verification checks the manifest format and status, regular files, nonzero
size, exact size and SHA-256, SQLite integrity, expected tables from the
currently installed Django models, and stored migration state. An error means
the bundle must not be used for restore. Verification does not print database
records.

To copy a bundle from a Docker volume to protected host storage, use:

```sh
sudo docker compose cp \
  web:/backups/meetinghouse-before-maintenance \
  /secure/backup-destination/
```

For the production Compose profile, add `--env-file .env -f compose.production.yaml`
to the `docker compose` command.

Choose a destination outside the repository, restrict its access, and use the
organization's approved encrypted/off-host storage process. The copy command
does not encrypt it.

## Restore to an isolated database

The restore command refuses production and training settings, requires an
explicit confirmation flag, verifies the selected bundle, and refuses any
target that already exists or matches the active database. It only creates a
new database file. It never overwrites an existing database.

First place a verified bundle in the development `/backups` directory. Create
an isolated parent directory and restore to a new path:

```sh
sudo docker compose exec web mkdir -p /tmp/meetinghouse-recovery
sudo docker compose exec web python manage.py restore_database_backup \
  /backups/meetinghouse-before-maintenance \
  --target /tmp/meetinghouse-recovery/restored.sqlite3 \
  --confirm-isolated-target
```

Validate the restored database with the same application code and models by
pointing Django at the isolated file for each command:

```sh
sudo docker compose exec \
  -e DJANGO_DB_PATH=/tmp/meetinghouse-recovery/restored.sqlite3 \
  web python manage.py check
sudo docker compose exec \
  -e DJANGO_DB_PATH=/tmp/meetinghouse-recovery/restored.sqlite3 \
  web python manage.py makemigrations --check --dry-run
sudo docker compose exec \
  -e DJANGO_DB_PATH=/tmp/meetinghouse-recovery/restored.sqlite3 \
  web python manage.py migrate --plan
```

The migration plan should be empty for a backup from the same application
version. Review it before applying anything; do not point validation commands
at a production database. Compare important records through Django, for
example:

```sh
sudo docker compose exec \
  -e DJANGO_DB_PATH=/tmp/meetinghouse-recovery/restored.sqlite3 \
  web python manage.py shell -c \
  'from apps.inventory.models import Asset, Room; print(Asset.objects.count(), Room.objects.count())'
```

The target file is inside the container. If it must be examined or retained on
the host, copy it out explicitly with `docker compose cp` to a protected path.

After validating a restored management database, regenerate a public training
catalog if needed:

```sh
sudo docker compose exec \
  -e DJANGO_DB_PATH=/tmp/meetinghouse-recovery/restored.sqlite3 \
  web python manage.py export_training_catalog \
  --output /tmp/meetinghouse-recovery/training-catalog.json
```

Follow [TRAINING.md](TRAINING.md) to securely transfer and import that catalog
into the separate training deployment. Do not use the training database as a
management restore target.

## Retention and cleanup

Automatic pruning is intentionally not implemented. The operator must retain
multiple verified bundles and preserve at least one known-good copy before
removing older files. Preview the bundle directories without deleting them:

```sh
sudo docker compose exec web find /backups \
  -mindepth 1 -maxdepth 1 -type d -name 'meetinghouse-*' -print
```

Verify any candidate before making a retention decision. This implementation
does not delete files, follow symlinks, or automatically prune during restore.
Use a separately reviewed storage-retention procedure to remove a bundle, and
never remove the only verified copy.

## Recovery limitations

A database backup is not a complete host or deployment backup. Provision the
correct production secret, environment variables, TLS certificates and
termination, hostnames, trusted proxy configuration, network/firewall rules,
Docker volumes, and external services separately. Validate restored data in an
isolated environment before making any operational change. This assignment
does not authorize or implement restoring over a production database.
