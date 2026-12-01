# Deployment Guide

## Development

The Linux workstation runs the development Docker Compose project.

The development environment is not the production environment.

## Deployment host

The eventual management deployment host should be selected and
approved before deployment.

## Access profiles

Management and training use separate production profiles.

### Management, inventory, and login

The management production profile includes the dashboard, inventory, notifications, reports, Broadcast Logs, login, and Django administration. Management, inventory, and administrative views require sign-in. Broadcast Logs is available only in this authenticated management profile. Make the site available to authorized administrators from the public and private building networks, primarily using the private network.

The management site must not be exposed to the public Internet. Do not configure Internet router port forwarding. Use approved network routing and access controls. `compose.production.yaml` binds the local reverse proxy to localhost by default; change `MANAGEMENT_BIND_ADDRESS` only to an approved host interface and put the required network controls in place.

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

Back up:

- The Django database.
- Uploaded documentation and media, if enabled.
- Deployment configuration.
- Required application data.

Keep backups protected and periodically test restoration.

## Changes

Test code on the development workstation before deployment.

Keep a record of deployed versions and changes.
