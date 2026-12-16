from django.urls import path

from . import views

# Two lists: one for /api/editors/ and one for /api/jobs/ (see config/urls.py)

editor_urls = [
    path("", views.editor_list),
    path("<int:editor_id>/", views.editor_detail),
]

job_urls = [
    path("", views.job_list),
    path("<int:job_id>/send-to-client/", views.send_to_client),
    path("edit/<str:token>/", views.editor_job),  # editor's pages
    path("edit/<str:token>/completed/", views.work_completed),
    path("edit/<str:token>/edited-video/", views.send_edited_video),
    path("video/<str:client_token>/", views.video_review),  # client's video page
]
