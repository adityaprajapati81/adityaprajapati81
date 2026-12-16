from django.urls import path

from . import views

urlpatterns = [
    path("", views.client_list),
    path("<int:client_id>/", views.client_detail),
]
