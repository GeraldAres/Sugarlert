import hashlib

from django.conf import settings
from django.core.cache import cache


def login_is_locked(identifier, remote_addr):
    return any(cache.get(key) for key in _lock_keys(identifier, remote_addr))


def record_login_failure(identifier, remote_addr):
    timeout = settings.LOGIN_RATE_LIMIT_LOCKOUT_SECONDS
    threshold = settings.LOGIN_RATE_LIMIT_FAILURES
    for key, lock_key in zip(
        _failure_keys(identifier, remote_addr),
        _lock_keys(identifier, remote_addr),
    ):
        if not cache.add(key, 1, timeout=timeout):
            try:
                count = cache.incr(key)
            except ValueError:
                if not cache.add(key, 1, timeout=timeout):
                    count = cache.incr(key)
                else:
                    count = 1
        else:
            count = 1
        if count >= threshold:
            cache.set(lock_key, True, timeout=timeout)
    return login_is_locked(identifier, remote_addr)


def clear_login_failures(identifier, remote_addr):
    cache.delete_many(
        (*_failure_keys(identifier, remote_addr), *_lock_keys(identifier, remote_addr))
    )


def _failure_keys(identifier, remote_addr):
    identity_hash = _digest(identifier.strip().casefold())
    address_hash = _digest(remote_addr or "unknown")
    return (
        f"login:failures:user:{identity_hash}",
        f"login:failures:ip:{address_hash}",
    )


def _lock_keys(identifier, remote_addr):
    identity_hash = _digest(identifier.strip().casefold())
    address_hash = _digest(remote_addr or "unknown")
    return (
        f"login:locked:user:{identity_hash}",
        f"login:locked:ip:{address_hash}",
    )


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
