# Deployment Guide

## Development

The Linux workstation runs the development Docker Compose project.

The development environment is not the production environment.

## Deployment host

The eventual management deployment host should be selected and
approved before deployment.

## Production environment and transport security

Copy `.env.production.example` to `.env`, then replace every example value
before using the management production profile. Generate a different strong
`DJANGO_SECRET_KEY` for each production profile (for example with
`docker compose run --rm web python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`). Never use a value from an example file, the development fallback, or a key printed in a committed document. Production-derived settings fail during startup when the key is missing, a placeholder, weak, or the known development fallback.

Set `DJANGO_ALLOWED_HOSTS` to the exact management hostnames and
`DJANGO_CSRF_TRUSTED_ORIGINS` to exact origins including their scheme, such as
`https://management.example.invalid`. Replace the `.invalid` example with the
approved host. Wildcard hosts and CSRF origins are rejected. Do not use a
hostname or origin that has not been approved for the meetinghouse deployment.

The repository does **not** establish the final TLS termination point. The
management Compose profile publishes only Nginx, on `127.0.0.1:8080` by
default; Gunicorn is exposed only on the Compose network. The checked-in Nginx
configuration listens on plain HTTP port 80, does not load certificates, and
overwrites `X-Forwarded-Proto` with the scheme it observed. No external proxy,
certificate path, or host-level TLS configuration is defined. Therefore the
current repository is not ready to expose management over a building network.
Nginx also replaces `X-Forwarded-For` with its direct peer address; if an
approved outer proxy is added, review both forwarded headers and ensure that
only trusted proxy values reach Django.

- `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` are always enabled in the
  management and training production settings. Browsers will not send these
  cookies over HTTP, so authenticated management use requires HTTPS.
- `DJANGO_SECURE_SSL_REDIRECT=0` is the explicit safe template value while the
  TLS endpoint remains undecided. Change it to `1` only after HTTPS is working
  through the configured Nginx TLS endpoint and the proxy-header setting below
  is enabled. Otherwise Django may redirect in a loop or redirect to a service
  with no HTTPS listener.
- `DJANGO_TRUSTED_PROXY_SSL_HEADER=0` keeps Django from treating a client
  supplied `X-Forwarded-Proto` as proof of HTTPS. Set it to `1` only when the
  request path is restricted to the trusted Nginx proxy and that proxy
  overwrites the header with its own scheme. The checked-in Nginx does this;
  it currently observes only HTTP. If TLS terminates at an external proxy,
  confirm how that proxy and Nginx convey a validated scheme before enabling
  either setting. Do not forward an unvalidated client header.
- `DJANGO_SECURE_HSTS_SECONDS=0` leaves HSTS disabled. HSTS can be enabled only
  after confirming HTTPS end-to-end for the management hostname and all
  intended clients. Choose a deliberate duration; subdomain and preload flags
  remain off.

After the approved proxy/TLS design is configured, run `check --deploy` using
the production settings and the exact deployment environment. Until then,
`security.W008` (HTTPS redirect) and `security.W004` (HSTS) are expected and
must be reported as unresolved; do not describe the profile as deployment
ready. Verify successful management login through HTTPS and confirm in browser
developer tools that session and CSRF `Set-Cookie` headers include `Secure`.

The development profile keeps its local-only fallback secret, `DEBUG=True`,
and non-secure cookies so localhost development remains convenient. The
training profile inherits the production secret requirement and secure-cookie
defaults, but has separate settings, database, environment file, and public-only
URLs. Its example also keeps redirects/HSTS off until its own network/TLS path
is confirmed.

## Access profiles

Management and training use separate production profiles.

### Management, inventory, and login

The management production profile includes the dashboard, inventory, notifications, reports, Broadcast Logs, login, and Django administration. Management, inventory, and administrative views require sign-in. Broadcast Logs is available only in this authenticated management profile. Make the site available to authorized administrators from the public and private building networks, primarily using the private network.

The management site must not be exposed to the public Internet. Do not configure Internet router port forwarding. Use approved network routing and access controls. `compose.production.yaml` binds the local reverse proxy to localhost by default; change `MANAGEMENT_BIND_ADDRESS` only to an approved host interface after TLS and access controls have been configured and reviewed.

If the management deployment needs Broadcast Logs, mount the separate
Meetinghouse Broadcast log directory into the web container as read-only and
set `BROADCAST_LOG_DIR` to that container path. Do not mount broadcast logs in
the training deployment. See [BROADCAST_LOGS.md](BROADCAST_LOGS.md) for the
source format and data limits.

### Training

Training pages require no sign-in. They should be available from both building networks, primarily the public network. “Public network” means the building's public network, not the public Internet.

Deploy training separately with `compose.training.yaml` and `config.settings.training`. This URL configuration registers only public training routes and does not provide Broadcast Logs, management, inventory, login, or administration. Do not expose the full management deployment as a way to publish training. Bind the training service to the approved building network interface and enforce network access at the host firewall or network gateway.

The training service uses a distinct secret, URL configuration, and no persistent management database volume. Keep it separate from the management deployment and its data.

## Backups

The management and development Compose profiles mount a dedicated persistent
backup destination at `/backups`. The development default is the host directory
`../meetinghouse-backups`; production uses the Docker volume
`meetinghouse_prod_backups` unless `MEETINGHOUSE_BACKUP_PATH` names a protected
host directory. The training-only service does not mount this storage. Keep the
destination administrator-only; database bundles contain user/account data.

Create operator-run, verified online SQLite backups with
`python manage.py backup_database`; recheck a bundle with
`python manage.py verify_database_backup /backups/<bundle>`. The restore
command only supports an explicitly confirmed new target under development
settings and refuses production/training settings and existing database paths.
Do not restore over a production database. See
[BACKUP_RESTORE.md](BACKUP_RESTORE.md) for exact commands, scope, validation,
off-host copy guidance, retention, and recovery limitations. Backup storage,
secrets, certificates, host configuration, and external logs are separate
recovery responsibilities.

## Changes

Test code on the development workstation before deployment.

Keep a record of deployed versions and changes.
