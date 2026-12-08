"""Import-level tests for isolated production and development settings."""

import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAFE_TEST_SECRET = (
    'audit-test-only-9Qf3Vw7Lm2Rk8Bx5Nc1Zp6Hs4Ty0Ua9D'
    'e7Gm3Kq8Wv2Jx5Pc'
)
BASE_ENVIRONMENT_KEYS = (
    'DJANGO_SETTINGS_MODULE',
    'DJANGO_SECRET_KEY',
    'DJANGO_ALLOWED_HOSTS',
    'DJANGO_CSRF_TRUSTED_ORIGINS',
    'DJANGO_SECURE_SSL_REDIRECT',
    'DJANGO_TRUSTED_PROXY_SSL_HEADER',
    'DJANGO_SECURE_HSTS_SECONDS',
)


class ProductionSecuritySettingsTests(SimpleTestCase):
    def load_profile(self, profile, values=None, script=None):
        environment = os.environ.copy()
        for key in BASE_ENVIRONMENT_KEYS:
            environment.pop(key, None)
        environment['DJANGO_SETTINGS_MODULE'] = profile
        environment.update(values or {})
        script = script or (
            'import json; from django.conf import settings; '
            'print(json.dumps({'
            '"debug": settings.DEBUG, '
            '"secret_configured": bool(settings.SECRET_KEY), '
            '"allowed_hosts": settings.ALLOWED_HOSTS, '
            '"csrf_origins": settings.CSRF_TRUSTED_ORIGINS, '
            '"redirect": getattr(settings, "SECURE_SSL_REDIRECT", False), '
            '"proxy_header": getattr(settings, "SECURE_PROXY_SSL_HEADER", None), '
            '"session_cookie_secure": settings.SESSION_COOKIE_SECURE, '
            '"csrf_cookie_secure": settings.CSRF_COOKIE_SECURE, '
            '"hsts_seconds": getattr(settings, "SECURE_HSTS_SECONDS", 0), '
            '"hsts_subdomains": getattr(settings, "SECURE_HSTS_INCLUDE_SUBDOMAINS", False), '
            '"hsts_preload": getattr(settings, "SECURE_HSTS_PRELOAD", False), '
            '"notifications_installed": "apps.notifications" in settings.INSTALLED_APPS'
            '}))'
        )
        return subprocess.run(
            [sys.executable, '-c', script],
            cwd=PROJECT_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def production_values(self, **extra):
        values = {
            'DJANGO_SECRET_KEY': SAFE_TEST_SECRET,
            'DJANGO_ALLOWED_HOSTS': 'management.example.invalid',
            'DJANGO_CSRF_TRUSTED_ORIGINS': 'https://management.example.invalid',
            'DJANGO_SECURE_SSL_REDIRECT': '0',
        }
        values.update(extra)
        return values

    def assert_profile_rejected(self, profile, values, setting_name):
        result = self.load_profile(profile, values)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(setting_name, result.stderr)

    def test_production_rejects_missing_secret(self):
        values = self.production_values()
        values.pop('DJANGO_SECRET_KEY')
        self.assert_profile_rejected(
            'config.settings.production', values, 'DJANGO_SECRET_KEY'
        )

    def test_production_rejects_empty_secret_without_echoing_it(self):
        result = self.load_profile(
            'config.settings.production',
            self.production_values(DJANGO_SECRET_KEY=''),
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)
        self.assertNotIn('audit-test-only', result.stderr)

    def test_production_rejects_known_development_fallback(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(
                DJANGO_SECRET_KEY='development-only-key-change-before-deployment'
            ),
            'DJANGO_SECRET_KEY',
        )

    def test_production_rejects_placeholder_or_weak_secret(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(
                DJANGO_SECRET_KEY='replace-this-with-a-long-random-local-secret'
            ),
            'DJANGO_SECRET_KEY',
        )

    def test_production_accepts_strong_external_secret_and_uses_secure_defaults(self):
        result = self.load_profile(
            'config.settings.production', self.production_values()
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertFalse(settings['debug'])
        self.assertTrue(settings['secret_configured'])
        self.assertEqual(settings['allowed_hosts'], ['management.example.invalid'])
        self.assertEqual(
            settings['csrf_origins'], ['https://management.example.invalid']
        )
        self.assertFalse(settings['redirect'])
        self.assertIsNone(settings['proxy_header'])
        self.assertTrue(settings['session_cookie_secure'])
        self.assertTrue(settings['csrf_cookie_secure'])
        self.assertEqual(settings['hsts_seconds'], 0)
        self.assertFalse(settings['hsts_subdomains'])
        self.assertFalse(settings['hsts_preload'])

    def test_production_rejects_wildcard_host(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(DJANGO_ALLOWED_HOSTS='*'),
            'DJANGO_ALLOWED_HOSTS',
        )

    def test_production_rejects_subdomain_host_pattern(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(DJANGO_ALLOWED_HOSTS='.example.invalid'),
            'DJANGO_ALLOWED_HOSTS',
        )

    def test_production_rejects_wildcard_csrf_origin(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(DJANGO_CSRF_TRUSTED_ORIGINS='https://*'),
            'DJANGO_CSRF_TRUSTED_ORIGINS',
        )

    def test_production_requires_exact_https_csrf_origins(self):
        for origin in (
            'http://management.example.invalid',
            'https://*.example.invalid',
            'https://management.example.invalid/path',
        ):
            with self.subTest(origin=origin):
                self.assert_profile_rejected(
                    'config.settings.production',
                    self.production_values(DJANGO_CSRF_TRUSTED_ORIGINS=origin),
                    'DJANGO_CSRF_TRUSTED_ORIGINS',
                )

    def test_production_requires_explicit_redirect_choice(self):
        values = self.production_values()
        values.pop('DJANGO_SECURE_SSL_REDIRECT')
        self.assert_profile_rejected(
            'config.settings.production', values, 'DJANGO_SECURE_SSL_REDIRECT'
        )

    def test_production_rejects_ambiguous_boolean_values(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(DJANGO_SECURE_SSL_REDIRECT='yes'),
            'DJANGO_SECURE_SSL_REDIRECT',
        )

    def test_redirect_requires_explicit_trusted_proxy(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(DJANGO_SECURE_SSL_REDIRECT='1'),
            'DJANGO_TRUSTED_PROXY_SSL_HEADER',
        )

    def test_trusted_proxy_redirect_recognizes_only_forwarded_https(self):
        script = (
            'import json; from django.test import RequestFactory; '
            'from django.middleware.security import SecurityMiddleware; '
            'from django.http import HttpResponse; '
            'middleware=SecurityMiddleware(lambda request: HttpResponse("ok")); '
            'factory=RequestFactory(); '
            'plain=middleware(factory.get("/", HTTP_HOST="management.example.invalid")); '
            'secure=middleware(factory.get("/", HTTP_HOST="management.example.invalid", '
            'HTTP_X_FORWARDED_PROTO="https")); '
            'print(json.dumps({"plain_status": plain.status_code, '
            '"plain_location": plain.get("Location"), '
            '"secure_status": secure.status_code}))'
        )
        result = self.load_profile(
            'config.settings.production',
            self.production_values(
                DJANGO_TRUSTED_PROXY_SSL_HEADER='1',
                DJANGO_SECURE_SSL_REDIRECT='1',
            ),
            script,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        behavior = json.loads(result.stdout)
        self.assertEqual(behavior['plain_status'], 301)
        self.assertTrue(behavior['plain_location'].startswith('https://'))
        self.assertEqual(behavior['secure_status'], 200)

    def test_hsts_requires_trusted_https_redirect(self):
        self.assert_profile_rejected(
            'config.settings.production',
            self.production_values(DJANGO_SECURE_HSTS_SECONDS='31536000'),
            'DJANGO_SECURE_HSTS_SECONDS',
        )

    def test_hsts_can_be_explicitly_enabled_without_subdomains_or_preload(self):
        result = self.load_profile(
            'config.settings.production',
            self.production_values(
                DJANGO_TRUSTED_PROXY_SSL_HEADER='1',
                DJANGO_SECURE_SSL_REDIRECT='1',
                DJANGO_SECURE_HSTS_SECONDS='31536000',
            ),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertEqual(settings['hsts_seconds'], 31536000)
        self.assertFalse(settings['hsts_subdomains'])
        self.assertFalse(settings['hsts_preload'])

    def test_development_remains_usable_without_external_secret(self):
        result = self.load_profile('config.settings.development')
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertTrue(settings['debug'])
        self.assertTrue(settings['secret_configured'])
        self.assertFalse(settings['session_cookie_secure'])
        self.assertFalse(settings['csrf_cookie_secure'])

    def test_training_requires_a_secret_but_keeps_its_public_profile(self):
        values = self.production_values()
        values.pop('DJANGO_SECRET_KEY')
        self.assert_profile_rejected(
            'config.settings.training', values, 'DJANGO_SECRET_KEY'
        )

        result = self.load_profile('config.settings.training', self.production_values())
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertFalse(settings['debug'])
        self.assertTrue(settings['session_cookie_secure'])
        self.assertFalse(settings['notifications_installed'])
