"""
Who is calling? Asked to the PHP part of the website.

The logins and the Create Account are in the PHP part (MySQL). When someone logs in,
their browser gets a login code and sends it with every request (header X-Auth-Token,
or ?auth=... for a download). Django doesn't keep logins: it sends that same code to
PHP's /api/auth/me and gets back who it is:

    { "user": { "id", "name", "role", "clientId", ... }, "account": { "id", "businessName", ... } }

PHP_API_URL (settings.py) is where the PHP API is:
    on your computer → http://127.0.0.1:8000/api   (the PHP server of "npm run local")
    on the real site → https://kraftcone.in/api

The answer is remembered for one minute, so PHP isn't asked again for every request.
"""

import json
import time
import urllib.error
import urllib.request

from django.conf import settings

_CACHE = {}  # login code → (time it expires, answer)
CACHE_SECONDS = 60


class PhpUnavailable(Exception):
    """The PHP part could not be reached (it is not running, or the address is wrong)."""


def login_code(request):
    return (request.headers.get("X-Auth-Token") or request.GET.get("auth") or "").strip()


def ask_php(path, code):
    """GET {PHP_API_URL}{path} as this login. Returns (status, data)."""
    req = urllib.request.Request(
        settings.PHP_API_URL.rstrip("/") + path,
        headers={"X-Auth-Token": code, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise PhpUnavailable(str(e)) from e


def who_is(request):
    """The logged-in person ({"user": ..., "account": ...}), or None if not logged in."""
    code = login_code(request)
    if not code:
        return None
    now = time.time()
    cached = _CACHE.get(code)
    if cached and cached[0] > now:
        return cached[1]

    status, data = ask_php("/auth/me", code)
    me = data if status == 200 and isinstance(data, dict) and data.get("user") else None
    if me:
        _CACHE[code] = (now + CACHE_SECONDS, me)
        if len(_CACHE) > 5000:  # keep the memory small
            _CACHE.clear()
    return me
