from django.urls import path

from . import views

urlpatterns = [
    path("", views.booking_list),
    path("<int:booking_id>/cancel/", views.cancel_booking),
    path("book/<str:token>/", views.book_slot),  # client's page
]
