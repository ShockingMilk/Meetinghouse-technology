"""Shared validation for production security settings."""

import os

from django.core.exceptions import ImproperlyConfigured


DEVELOPMENT_SECRET = 'development-only-key-change-before-deployment'
EXAMPLE_SECRETS = {
    'replace-this-with-a-long-random-local-secret',
    'replace-with-a-different-long-random-secret',
}


def validate_production_secret(secret):
    """Reject missing, placeholder, weak, or known development secret keys."""
    if not secret or not secret.strip() or secret != secret.strip():
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY must be set to a strong, unique production value.'
        )

    normalized = secret.casefold()
    if (
        secret == DEVELOPMENT_SECRET
        or secret in EXAMPLE_SECRETS
        or normalized.startswith(('django-insecure-', 'replace-', 'change-me-'))
        or len(secret) < 50
        or len(set(secret)) < 5
    ):
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY must be set to a strong, unique production value.'
        )


def environment_bool(name, *, default=False):
    """Read a strict 0/1 environment flag without accepting ambiguous values."""
    value = os.environ.get(name)
    if value is None:
        return default
    if value == '1':
        return True
    if value == '0':
        return False
    raise ImproperlyConfigured(f'{name} must be either 1 or 0.')


def environment_int(name, *, default=0):
    """Read a non-negative integer setting or fail with a safe message."""
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ImproperlyConfigured(f'{name} must be a non-negative integer.') from None
    if parsed < 0:
        raise ImproperlyConfigured(f'{name} must be a non-negative integer.')
    return parsed


def environment_csv(name, *, default=''):
    """Read a comma-separated list, dropping whitespace and empty entries."""
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]
