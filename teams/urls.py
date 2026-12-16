from django.urls import path

from . import views

urlpatterns = [
    path("", views.team_list),
    path("shoot/<str:token>/", views.shooter_team),  # shooter's pages
    path("shoot/<str:token>/completed/", views.shoot_completed),
    path("shoot/<str:token>/raw-data/", views.send_raw_data),
]
