import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .broadcast_logs import (
    _assign_sessions,
    _component_activity,
    _parse_line,
    export_json,
    filter_events,
    read_broadcast_logs,
)


class BroadcastLogReaderTests(TestCase):
    def test_parses_source_format_and_masks_sensitive_values(self):
        event = _parse_line(
            "2026-11-13 12:56:46,579 | ERROR | broadcast.obs | "
            "Request failed for http://person:password@127.0.0.1 token=abc123 [fe80::1]",
            "broadcast.log",
            7,
        )
        self.assertEqual(event["severity"], "error")
        self.assertEqual(event["component"], "Obs")
        self.assertNotIn("password", event["raw"])
        self.assertNotIn("abc123", event["raw"])
        self.assertNotIn("127.0.0.1", event["raw"])
        self.assertNotIn("fe80::1", event["raw"])

    def test_masks_urls_and_multword_authorization_values(self):
        event = _parse_line(
            '2026-11-13 12:56:46,579 | ERROR | broadcast.obs | '
            'Authorization: Bearer private-token; endpoint=https://device.local:4455/ws',
            "broadcast.log",
            8,
        )
        self.assertNotIn("private-token", event["raw"])
        self.assertNotIn("device.local", event["raw"])
        self.assertIn("[connection details redacted]", event["raw"])

    def test_ignores_malformed_lines(self):
        self.assertIsNone(_parse_line("not a structured log entry", "broadcast.log", 1))

    @override_settings(BROADCAST_LOG_DIR="")
    def test_unconfigured_logs_are_reported_unavailable(self):
        result = read_broadcast_logs()
        self.assertEqual(result["state"], "unavailable")
        self.assertEqual(result["events"], [])

    def test_recent_logs_are_parsed_and_old_logs_are_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory, "broadcast.log")
            log_path.write_text(
                "2026-11-13 12:56:46,579 | WARNING | broadcast.audio.router | "
                "Preferred microphone unavailable\n",
                encoding="utf-8",
            )
            observed_at = timezone.make_aware(datetime(2026, 11, 13, 13, 0))
            os.utime(log_path, (observed_at.timestamp(), observed_at.timestamp()))
            with override_settings(BROADCAST_LOG_DIR=directory):
                recent = read_broadcast_logs(now=observed_at)
                old = read_broadcast_logs(now=observed_at + timedelta(days=3))
        self.assertEqual(recent["state"], "available")
        self.assertEqual(old["state"], "stale")
        self.assertEqual(recent["events"][0]["severity"], "warning")

    def test_session_windows_are_inferred_from_controller_lifecycle(self):
        start = timezone.make_aware(datetime(2026, 11, 2, 9, 0))
        events = [
            {"timestamp": start, "message": "Starting Meetinghouse Broadcast Controller."},
            {"timestamp": start + timedelta(minutes=1), "message": "OBS Virtual Camera started."},
            {"timestamp": start + timedelta(minutes=2), "message": "Broadcast controller stopped."},
        ]
        choices, current = _assign_sessions(events)
        self.assertIn("Unassigned", choices)
        self.assertEqual(current, "")
        self.assertEqual(events[1]["session"], choices[0])

    def test_current_session_filter_does_not_show_unrelated_history_when_none_active(self):
        self.assertEqual(filter_events([], {"quick": "current-session"}, current_session=""), [])

    def test_combined_search_severity_component_and_type_filters(self):
        events = [
            _parse_line(
                "2026-11-13 12:56:46,579 | ERROR | broadcast.obs | Dropped frame",
                "broadcast.log", 1,
            ),
            _parse_line(
                "2026-11-13 12:56:47,579 | WARNING | broadcast.audio.router | Dropped sample",
                "broadcast.log", 2,
            ),
        ]
        matches = filter_events(events, {
            "q": "dropped", "severity": "error-or-critical",
            "component": "broadcast.obs", "event_type": "error",
        })
        self.assertEqual([event["line_number"] for event in matches], [1])

    def test_component_activity_reports_unknown_or_problem_without_claiming_health(self):
        warning = _parse_line(
            "2026-11-13 12:56:46,579 | WARNING | broadcast.audio.router | Input fallback",
            "broadcast.log", 1,
        )
        states = {item["name"]: item["status"] for item in _component_activity([warning])}
        self.assertEqual(states["Audio system"], "Problem reported")
        self.assertEqual(states["OBS"], "Unknown")
        self.assertNotIn("Healthy", states.values())

    def test_json_export_uses_safe_record_fields(self):
        now = timezone.now()
        event = {
            "timestamp": now, "severity_label": "Warning", "component": "Audio",
            "event_type": "warning", "message": "Fallback active", "session": "Unassigned",
            "source": "broadcast.log", "line_number": 1, "raw": "safe log line",
        }
        exported = json.loads(export_json([event]))
        self.assertEqual(exported[0]["raw"], "safe log line")


class BroadcastLogViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.url = reverse("management:broadcast_logs")

    def test_page_requires_authentication(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    @override_settings(ROOT_URLCONF="config.training_urls", TRAINING_ONLY=True)
    def test_training_profile_keeps_training_public_and_broadcast_logs_unavailable(self):
        training_response = self.client.get("/training/")
        logs_response = self.client.get("/management/broadcast-logs/")
        self.assertEqual(training_response.status_code, 200)
        self.assertEqual(logs_response.status_code, 404)

    @override_settings(BROADCAST_LOG_DIR="")
    def test_authenticated_page_displays_unavailable_without_claiming_health(self):
        user = get_user_model().objects.create_user(username="broadcast-viewer", password="secret")
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Unavailable")
        self.assertContains(response, "Unknown")
        self.assertNotContains(response, "Healthy")

    def test_page_renders_sanitized_event_details_and_problem_state(self):
        user = get_user_model().objects.create_user(username="broadcast-operator", password="secret")
        self.client.force_login(user)
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory, "broadcast.log")
            now = timezone.localtime(timezone.now())
            stamp = now.strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
            log_path.write_text(
                f"{stamp} | WARNING | broadcast.audio.router | "
                "Preferred input unavailable at 10.20.30.40\n",
                encoding="utf-8",
            )
            with override_settings(BROADCAST_LOG_DIR=directory):
                response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Preferred input unavailable")
        self.assertContains(response, "Audio system")
        self.assertContains(response, "Problem reported")
        self.assertContains(response, "Sanitized source record")
        self.assertNotContains(response, "10.20.30.40")

    def test_json_export_uses_same_filtered_records_and_requires_login(self):
        self.assertEqual(self.client.get(f"{self.url}?export=json").status_code, 302)
        user = get_user_model().objects.create_user(username="broadcast-exporter", password="secret")
        self.client.force_login(user)
        with patch("apps.management.views.read_broadcast_logs") as reader:
            reader.return_value = {
                "state": "available", "state_label": "Available", "state_message": "Readable",
                "last_updated": None, "read_at": timezone.now(), "sources": ["broadcast.log"],
                "events": [], "component_activity": [
                    {"name": "OBS", "status": "Unknown", "last_event": None},
                ], "session_choices": ["Unassigned"],
                "current_session": "",
            }
            response = self.client.get(f"{self.url}?export=json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(json.loads(response.content), [])
