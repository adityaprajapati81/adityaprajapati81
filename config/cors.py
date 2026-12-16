"""
Lets the Kraftcone website call this backend from another address (called "CORS").

On the live site the website is at https://kraftcone.in and this backend at
https://api.kraftcone.in. Browsers block requests between two different addresses
unless the backend says "this website is allowed". This file says it, but ONLY for
the websites listed in CORS_ALLOWED_ORIGINS (config/settings.py).

Written in plain Django (no extra package), so it is easy to read.
"""

from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin", "")
        allowed = origin in settings.CORS_ALLOWED_ORIGINS

        # Before a POST/PATCH/DELETE, the browser first asks "may I?" with an OPTIONS
        # request (a "preflight"). Answer it here, without running any view.
        if request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers:
            response = HttpResponse(status=200 if allowed else 403)
        else:
            response = self.get_response(request)

        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Content-Type, X-Auth-Token"  # X-Auth-Token: the login code
            response["Access-Control-Max-Age"] = "86400"  # the browser may remember this for a day
            response["Vary"] = "Origin"
        return response
