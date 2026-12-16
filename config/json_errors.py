"""
When something goes wrong inside Django, answer with JSON (not an HTML error page),
so the website can show the reason in its popup.

While testing (DEBUG=True) the real reason is shown, e.g.
    'relation "shootdata_clientshootdata" does not exist'  → run: python manage.py migrate
    'connection ... failed'                                → PostgreSQL is not running
On the real server (DEBUG=False) only a short message is shown; the details go to the log.
"""

import logging

from django.conf import settings
from django.http import JsonResponse

logger = logging.getLogger("django.request")


class JsonErrorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not request.path.startswith("/api/"):
            return None  # the Django admin pages keep Django's normal error pages
        logger.exception("Work Scheduler error on %s", request.path)
        message = "Something went wrong on the Django server. Please try again."
        if settings.DEBUG:
            message += f" [Details for testing: {type(exception).__name__}: {exception}]"
        return JsonResponse({"error": message}, status=500)
