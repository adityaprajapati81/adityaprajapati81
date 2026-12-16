"""
All the web addresses (URLs) of the backend.

Every API address starts with /api/. The details of each part are in that
app's urls.py and views.py (e.g. clients/urls.py and clients/views.py).
"""

from django.contrib import admin
from django.urls import include, path

from editing.urls import editor_urls, job_urls

urlpatterns = [
    path("admin/", admin.site.urls),  # Django's built-in admin, to look at the data
    path("api/clients/", include("clients.urls")),
    path("api/plans/", include("plans.urls")),
    path("api/bookings/", include("scheduling.urls")),
    path("api/teams/", include("teams.urls")),
    path("api/editors/", include(editor_urls)),
    path("api/jobs/", include(job_urls)),
    path("api/notifications/", include("notifications.urls")),
    path("api/files/", include("uploads.urls")),
    path("api/shoot-data/", include("shootdata.urls")),  # client: Shoot Completed + shoot data
]
