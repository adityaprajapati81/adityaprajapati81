from django.urls import path

from . import views

urlpatterns = [
    path("", views.shoot_data_list),
    path("<int:item_id>/assign-editor/", views.assign_editor),
    path("<int:item_id>/received/", views.mark_received),
    path("<int:item_id>/file/", views.download),
    path("<int:item_id>/edited/", views.edit_done),
    path("<int:item_id>/edited-file/", views.download_edited),
]
