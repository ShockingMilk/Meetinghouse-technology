"""Read-only access to the separate Meetinghouse Broadcast log files."""

import json
import ipaddress
import re
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone


LOG_LINE = re.compile(
    r"^(?P<timestamp>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})"
    r"\s*\|\s*(?P<severity>[A-Z]+)\s*\|\s*(?P<component>[^|]+)"
    r"\s*\|\s*(?P<message>.*)$"
)
SECRET_VALUE = re.compile(
    r"(?i)(password|token|secret|authorization|api[_ -]?key)"
    r"[\"']?(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|"
    r"[^\s,;]+(?:\s+[^\s,;]+)?)"
)
URL_WITH_CREDENTIALS = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/@:]+:[^\s/@]+@[^\s]+", re.I)
URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"'<>]+", re.I)
IP_ADDRESS = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
IPV6_CANDIDATE = re.compile(r"(?<![0-9a-f:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![0-9a-f:])", re.I)

MAX_FILE_BYTES = 1_048_576
MAX_LINES_PER_FILE = 5_000
MAX_EVENTS = 2_500
STALE_AFTER = timedelta(hours=24)


def _safe_text(value):
    """Remove credential and endpoint values before showing source records."""
    value = URL_WITH_CREDENTIALS.sub("[connection details redacted]", value)
    value = SECRET_VALUE.sub(r"\1\2[redacted]", value)
    value = URL.sub("[connection details redacted]", value)
    value = IP_ADDRESS.sub("[address redacted]", value)

    def redact_ipv6(match):
        candidate = match.group(0)
        try:
            ipaddress.IPv6Address(candidate)
        except ipaddress.AddressValueError:
            return candidate
        return "[address redacted]"

    return IPV6_CANDIDATE.sub(redact_ipv6, value)


def _parse_line(line, source, line_number):
    match = LOG_LINE.match(line.rstrip("\r\n"))
    if not match:
        return None
    try:
        timestamp = datetime.strptime(
            match.group("timestamp"), "%Y-%m-%d %H:%M:%S,%f"
        )
        timestamp = timezone.make_aware(timestamp, timezone.get_current_timezone())
    except (ValueError, OverflowError):
        return None

    severity = match.group("severity").upper()
    component_path = match.group("component").strip()
    message = match.group("message").strip()
    component = component_path.removeprefix("broadcast.").replace(".", " ").title()
    lowered = message.lower()
    if severity in {"CRITICAL", "FATAL"}:
        normalized_severity = "critical"
    elif severity == "ERROR":
        normalized_severity = "error"
    elif severity == "WARNING":
        normalized_severity = "warning"
    else:
        normalized_severity = "info"
    event_type = "error" if normalized_severity in {"critical", "error"} else (
        "warning" if normalized_severity == "warning" else "activity"
    )
    if "exception" in lowered or "traceback" in lowered:
        event_type = "exception"
    safe_record = _safe_text(line.rstrip("\r\n"))
    return {
        "id": f"{source}:{line_number}",
        "timestamp": timestamp,
        "severity": normalized_severity,
        "severity_label": severity.title(),
        "component": component,
        "component_key": component_path,
        "event_type": event_type,
        "message": _safe_text(message),
        "session": "Unassigned",
        "source": source,
        "line_number": line_number,
        "raw": safe_record,
    }


def _read_tail(path, source):
    """Read only a bounded tail from an explicitly named log file."""
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - MAX_FILE_BYTES))
            content = stream.read(MAX_FILE_BYTES).decode("utf-8", errors="replace")
        lines = content.splitlines()[-MAX_LINES_PER_FILE:]
        # Position is relative to the retained tail so we never scan old bytes
        # just to calculate a physical line number in a rotated log.
        first_line_number = 1
        events = []
        continuation_target = None
        for offset, line in enumerate(lines):
            event = _parse_line(line, source, first_line_number + offset)
            if event:
                events.append(event)
                continuation_target = event if event["severity"] in {"error", "critical"} else None
            elif continuation_target and line.strip() and (
                line.lstrip().startswith("Traceback")
                or line.startswith((" ", "\t"))
                or "Error:" in line
            ):
                continuation = _safe_text(line.strip())
                continuation_target["message"] += "\n" + continuation
                continuation_target["raw"] += "\n" + continuation
                if "traceback" in continuation.casefold() or "error" in continuation.casefold():
                    continuation_target["event_type"] = "exception"
        return events, path.stat().st_mtime
    except (OSError, PermissionError):
        return [], None


def read_broadcast_logs(now=None):
    """Return recent log entries and a cautious source availability summary."""
    now = now or timezone.now()
    configured_dir = getattr(settings, "BROADCAST_LOG_DIR", "")
    if not configured_dir:
        return _unavailable("Broadcast log directory is not configured.", now)

    root = Path(configured_dir).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return _unavailable("Configured Broadcast log directory is unavailable.", now)

    events = []
    mtimes = []
    sources_found = []
    # The source uses Python RotatingFileHandler with five backups.
    source_files = ["broadcast.log", *(f"broadcast.log.{n}" for n in range(1, 6)), "launcher.log"]
    for filename in source_files:
        path = (root / filename).resolve()
        if path.parent != root or not path.is_file():
            continue
        sources_found.append(filename)
        parsed, mtime = _read_tail(path, filename)
        events.extend(parsed)
        if mtime is not None:
            mtimes.append(mtime)
    events.sort(key=lambda event: event["timestamp"], reverse=True)
    session_choices, current_session = _assign_sessions(events)
    events = events[:MAX_EVENTS]

    updated_at = (
        datetime.fromtimestamp(max(mtimes), tz=timezone.get_current_timezone())
        if mtimes else None
    )
    age = now - updated_at if updated_at else None
    if not sources_found:
        state = "unavailable"
        message = "No supported Broadcast log files were found in the configured directory."
    elif updated_at is None:
        state = "unavailable"
        message = "The Broadcast log files could not be read. Check directory permissions."
    elif age > STALE_AFTER:
        state = "stale"
        message = "Log files are readable, but no recent write has been recorded."
    else:
        state = "available"
        message = "Broadcast log files are readable. Component health is not reported by these logs."

    return {
        "state": state,
        "state_label": {"available": "Available", "stale": "Stale data", "unavailable": "Unavailable"}[state],
        "state_message": message,
        "last_updated": updated_at,
        "read_at": now,
        "sources": sources_found,
        "events": events,
        "component_activity": _component_activity(events),
        "session_choices": session_choices,
        "current_session": current_session,
    }


def _unavailable(message, now):
    return {
        "state": "unavailable",
        "state_label": "Unavailable",
        "state_message": message,
        "last_updated": None,
        "read_at": now,
        "sources": [],
        "events": [],
        "component_activity": _component_activity([]),
        "session_choices": ["Unassigned"],
        "current_session": "",
    }


def _component_activity(events):
    """Report observed log activity without treating silence as healthy."""
    components = [
        ("OBS", ("obs",)),
        ("PTZ camera", ("camera", "visca")),
        ("Audio system", ("audio",)),
        ("Broadcast controller", ("lifecycle",)),
        ("Monitoring service", ("monitor", "health")),
        ("Network", ("network", "net")),
    ]
    results = []
    for label, aliases in components:
        matching = [
            event for event in events
            if any(alias in event["component_key"].lower() for alias in aliases)
        ]
        reported_problem = any(
            event["severity"] in {"warning", "error", "critical"}
            for event in matching
        )
        results.append({
            "name": label,
            "status": (
                "Problem reported" if reported_problem
                else "Activity reported" if matching
                else "Unknown"
            ),
            "last_event": matching[0]["timestamp"] if matching else None,
        })
    return results


def _assign_sessions(events):
    """Infer session windows from the controller's lifecycle log messages."""
    chronological = sorted(events, key=lambda event: event["timestamp"])
    active_session = ""
    latest_session = ""
    latest_is_open = False
    labels = []
    for event in chronological:
        message = event["message"].casefold()
        if "starting meetinghouse broadcast controller" in message:
            active_session = event["timestamp"].strftime("%b %-d, %Y %I:%M:%S %p")
            latest_session = active_session
            latest_is_open = True
            labels.append(active_session)
        elif active_session:
            labels.append(active_session)
            if "broadcast controller stopped" in message:
                latest_is_open = False
                active_session = ""
        else:
            labels.append("Unassigned")
        event["session"] = labels[-1]
    choices = list(dict.fromkeys(event["session"] for event in chronological))
    if "Unassigned" not in choices:
        choices.append("Unassigned")
    return choices, latest_session if latest_is_open else ""


def filter_events(events, filters, now=None, current_session=""):
    now = now or timezone.now()
    query = (filters.get("q") or "").strip().casefold()
    severity = filters.get("severity", "")
    component = filters.get("component", "")
    event_type = filters.get("event_type", "")
    session = filters.get("session", "")
    source = filters.get("source", "")
    start = filters.get("start")
    end = filters.get("end")
    quick = filters.get("quick", "")
    if quick == "last-hour":
        start = now - timedelta(hours=1)
    elif quick == "last-day":
        start = now - timedelta(hours=24)
    elif quick == "errors":
        severity = "error-or-critical"
    elif quick == "warnings":
        severity = "warning-or-higher"
    elif quick == "current-session":
        session = current_session
        if not session:
            return []
    filtered = []
    for event in events:
        haystack = f"{event['message']} {event['component']} {event['source']} {event['event_type']}".casefold()
        if query and query not in haystack:
            continue
        if severity == "error-or-critical" and event["severity"] not in {"error", "critical"}:
            continue
        if severity == "warning-or-higher" and event["severity"] not in {"warning", "error", "critical"}:
            continue
        if severity and severity not in {"error-or-critical", "warning-or-higher"} and event["severity"] != severity:
            continue
        if component and component.casefold() not in event["component_key"].casefold():
            continue
        if event_type and event["event_type"] != event_type:
            continue
        if session and event["session"] != session:
            continue
        if source and event["source"] != source:
            continue
        if start and event["timestamp"] < start:
            continue
        if end and event["timestamp"] > end:
            continue
        filtered.append(event)
    return filtered


def export_json(events):
    records = []
    for event in events:
        records.append({
            "timestamp": event["timestamp"].isoformat(),
            "severity": event["severity_label"],
            "component": event["component"],
            "event_type": event["event_type"],
            "message": event["message"],
            "session": event["session"],
            "source": event["source"],
            "tail_line_number": event["line_number"],
            "raw": event["raw"],
        })
    return json.dumps(records, ensure_ascii=False, indent=2)
