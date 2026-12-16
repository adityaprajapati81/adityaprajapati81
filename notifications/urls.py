from django.urls import path

from . import views

urlpatterns = [
    path("", views.notification_list),
    path("read-all/", views.mark_all_read),
]
