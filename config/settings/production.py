'''Deployment settings for the private management environment'''
import os
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured

from .base import *
from config.security import (
    environment_bool,
    environment_csv,
    environment_int,
    validate_production_secret,
)

DEBUG = False

# The base settings deliberately retain a convenient local-development key.
# Every production-derived profile must instead provide a unique strong key.
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
validate_production_secret(SECRET_KEY)

ALLOWED_HOSTS = environment_csv('DJANGO_ALLOWED_HOSTS')
if not ALLOWED_HOSTS or any('*' in host for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured(
        'DJANGO_ALLOWED_HOSTS must contain explicit hostnames and cannot use a wildcard.'
    )
if any(host.startswith('.') or '?' in host for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured(
        'DJANGO_ALLOWED_HOSTS must contain exact hostnames, not subdomain patterns.'
    )

CSRF_TRUSTED_ORIGINS = environment_csv('DJANGO_CSRF_TRUSTED_ORIGINS')
for origin in CSRF_TRUSTED_ORIGINS:
    parsed_origin = urlsplit(origin)
    if (
        '*' in origin
        or parsed_origin.scheme != 'https'
        or not parsed_origin.netloc
        or parsed_origin.username
        or parsed_origin.password
        or parsed_origin.path not in ('', '/')
        or parsed_origin.query
        or parsed_origin.fragment
    ):
        raise ImproperlyConfigured(
            'DJANGO_CSRF_TRUSTED_ORIGINS must contain exact HTTPS origins without paths or credentials.'
        )

INSTALLED_APPS += [
    'apps.notifications',
]

# Secure-only cookies do not depend on where TLS terminates. When the site is
# still served over HTTP, these cookies will not be sent, intentionally making
# authenticated workflows unavailable until HTTPS is correctly provided.
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Trust only the explicitly configured proxy boundary. The repository's Nginx
# overwrites X-Forwarded-Proto with its own $scheme, and Gunicorn is not
# published on a host port. Enable this only if Nginx is the TLS endpoint (or
# the approved proxy chain is updated to provide an equally trusted value).
TRUSTED_PROXY_SSL_HEADER = environment_bool(
    'DJANGO_TRUSTED_PROXY_SSL_HEADER',
    default=False,
)
SECURE_PROXY_SSL_HEADER = (
    ('HTTP_X_FORWARDED_PROTO', 'https') if TRUSTED_PROXY_SSL_HEADER else None
)

if 'DJANGO_SECURE_SSL_REDIRECT' not in os.environ:
    raise ImproperlyConfigured(
        'Set DJANGO_SECURE_SSL_REDIRECT explicitly to 0 or 1 in production.'
    )
SECURE_SSL_REDIRECT = environment_bool(
    'DJANGO_SECURE_SSL_REDIRECT',
    default=False,
)
if SECURE_SSL_REDIRECT and not TRUSTED_PROXY_SSL_HEADER:
    raise ImproperlyConfigured(
        'Enable DJANGO_TRUSTED_PROXY_SSL_HEADER only for the confirmed trusted TLS proxy before enabling HTTPS redirects.'
    )

# HSTS remains opt-in. Only set a duration after HTTPS is confirmed end to end.
SECURE_HSTS_SECONDS = environment_int('DJANGO_SECURE_HSTS_SECONDS', default=0)
if SECURE_HSTS_SECONDS and not (SECURE_SSL_REDIRECT and TRUSTED_PROXY_SSL_HEADER):
    raise ImproperlyConfigured(
        'DJANGO_SECURE_HSTS_SECONDS requires HTTPS redirects and a trusted TLS proxy.'
    )
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
