# Broadcast Logs

## Purpose and access

Broadcast Logs is a read-only, authenticated management page at
`/management/broadcast-logs/`. It reads recent files from the separate
Meetinghouse Broadcast project. It does not run or control that project, OBS,
Zoom, the camera, or the audio system. The training-only deployment does not
register this route.

The page offers severity summaries, observed component activity, message and
component search, severity/event/source/session filters, date/time range,
quick filters, pagination, refresh controls, event details, nearby events,
copy, and JSON export. Refresh reads the files again. Auto-refresh reloads the
page every 30 seconds and can be paused. Export applies the same filters as the
event list.

## Current source format

The current Broadcast controller uses Python's rotating text logger with lines
formatted as:

```text
2026-11-13 12:56:46,579 | INFO | broadcast.audio.service | Audio service stopped.
```

The application reads `broadcast.log`, its five numbered rotations, and
`launcher.log` when present. It does not currently receive JSONL events or
`session.json` from Meetinghouse Broadcast. The dashboard parses the controller
text format and keeps bounded recent tails (up to 1 MiB and 5,000 lines per
file, with up to 2,500 events shown). Source line references are positions
within the retained tail, not absolute file offsets. It skips unrecognized lines, except for
indented traceback lines attached to an error event. Full source data is not
copied into the Django database.

Broadcast controller sessions are inferred from its “Starting Meetinghouse
Broadcast Controller” and “Broadcast controller stopped” log messages. The
current-session quick filter works only while the latest inferred session has
no stop record. Records outside a recognized lifecycle window are marked
Unassigned. These are useful investigation groupings, not authoritative session
IDs.

The source logs report actions and events, not a complete health protocol.
“Activity reported” means a matching component logger wrote an event; “Unknown”
means no matching event was found in the bounded log window. Neither state
asserts that a device is healthy or failed. Monitoring availability reflects
whether configured logs can be read and whether the latest file update is
within 24 hours. Missing and stale logs are labeled explicitly.

Before display or export, the reader masks password/token/secret/API-key values,
credential-bearing URLs, and IPv4 addresses. Event details show the sanitized
text record because the current source has no structured metadata object.

## Development setup

The development Compose file mounts the sibling Broadcast project's logs at
`/broadcast-logs` read-only. Set `BROADCAST_LOG_DIR=/broadcast-logs` (already
present in `.env.example`) for the Django process. The expected sibling path is
`../meetinghouse-broadcast/logs` relative to this repository. Restart the web
container after changing the Compose mount or environment.

If the Broadcast project lives elsewhere, change the source bind mount in
`compose.yaml` and keep the destination read-only. Never configure a path from
a web request. The reader only opens its fixed log filenames under
`BROADCAST_LOG_DIR`.

For production, mount the approved Broadcast log directory read-only into the
management web container and set `BROADCAST_LOG_DIR` to that container path.
Keep the log files on the management network and apply filesystem permissions
that allow the web process to read them without write access. Do not mount the
files into the public training-only deployment.

## Limitations and next integration point

The current source does not provide JSONL event records, `session.json`,
component health snapshots, explicit event types, network status, or stable
broadcast session identifiers. The page therefore does not invent those
fields. It derives event type from log severity and error/traceback wording,
and reports only component activity. Session identifiers and trustworthy
component health require a future, separately reviewed monitoring-format
change in the Broadcast project. This website phase does not change that
project.
