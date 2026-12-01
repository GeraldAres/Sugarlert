"""Isolated settings for the Django test command."""

import os

os.environ["USE_SQLITE"] = "1"
os.environ["DEBUG"] = "True"
os.environ["SECRET_KEY"] = "test-only-secret-key"
os.environ["CACHE_BACKEND"] = "local"

from .settings import *  # noqa: E402,F403

DATABASES["default"]["NAME"] = ":memory:"
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "sugarlert-test-cache",
    }
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
