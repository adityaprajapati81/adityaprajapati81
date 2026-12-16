from django.urls import path

from . import views

urlpatterns = [
    path("", views.upload_file),
    path("<int:file_id>/download/", views.download_file),
]
