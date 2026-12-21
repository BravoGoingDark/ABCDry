"""Slow down password guessing on the two sign-in endpoints (web and app).

Failed sign-ins are counted per username in the Django cache. After
MAX_FAILURES within WINDOW_S the username is refused (HTTP 429) until the
window started by its first failure ends, even with the right password, so
guessing cannot simply carry on. A successful sign-in clears the counter.

Counted per username, not per client address: behind Render's proxy
REMOTE_ADDR is the proxy, and X-Forwarded-For can be set by the client.
Trade-off: someone who knows a username can keep that account locked out
for one window at a time; the short window keeps that cheap to wait out.
The default cache is per process (LocMemCache): with several workers each
keeps its own count, which still bounds guessing to workers x MAX_FAILURES.
"""
import hashlib

from django.core.cache import cache

MAX_FAILURES = 10
WINDOW_S = 15 * 60


def _key(username):
    name = (username or '').strip().lower().encode('utf-8', 'replace')
    return 'login-fail:' + hashlib.sha256(name).hexdigest()[:40]


def blocked(username):
    return (cache.get(_key(username)) or 0) >= MAX_FAILURES


def failed(username):
    key = _key(username)
    if not cache.add(key, 1, WINDOW_S):
        try:
            cache.incr(key)       # keeps the expiry set by the first failure
        except ValueError:        # expired between add() and incr()
            cache.set(key, 1, WINDOW_S)


def succeeded(username):
    cache.delete(_key(username))
