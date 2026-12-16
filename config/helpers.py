"""
Small helper functions used by the views of every app.

    read_json(request)  → the data the frontend sent, as a Python dict
    send(data)          → send data back to the frontend as JSON
    error(message)      → send an error message back to the frontend
    make_token()        → a random, hard-to-guess code for private links
    date_text(value)    → a date or time as text ("" when it is empty)
"""

import json
import secrets

from django.http import JsonResponse


def read_json(request):
    """Return the JSON body of a request as a dict ({} if the body is empty)."""
    if not request.body:
        return {}
    try:
        return json.loads(request.body)
    except json.JSONDecodeError:
        return {}


def send(data, status=200):
    """Send a dict or a list back to the frontend as JSON."""
    # safe=False lets us send lists too, not only dicts
    return JsonResponse(data, status=status, safe=False)


def error(message, status=400):
    """Send an error back to the frontend. The frontend shows the message to the user.

    Common status codes:
      400 → the data sent is wrong (e.g. a field is missing)
      404 → not found (e.g. a link that doesn't exist)
      409 → conflict (e.g. the slot is already booked, the name is already taken)
    """
    return JsonResponse({"error": message}, status=status)


def make_token():
    """A random code for a private link, e.g. 'Xk3p9Qw2vR7tLm1aBc4dEf'.

    Uses Python's `secrets` module, which is made for things that must be hard to guess.
    """
    return secrets.token_urlsafe(16)


def date_text(value):
    """Turn a date/datetime into text for the frontend, or "" when it is empty."""
    return value.isoformat() if value else ""
