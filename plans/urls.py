from django.urls import path

from . import views

urlpatterns = [
    path("", views.plan_list),
    path("<int:plan_id>/", views.plan_detail),
    path("<int:plan_id>/send-for-review/", views.send_for_review),
    path("review/<str:token>/", views.plan_review),  # client's page
]
