from django.contrib import admin

from .models import ClientShootData


@admin.register(ClientShootData)
class ClientShootDataAdmin(admin.ModelAdmin):
    list_display = ["id", "account_id", "client_id", "booking_id", "kind", "sent_at", "editor_user_id", "editor_assigned_at"]
    list_filter = ["kind", "account_id"]
    search_fields = ["link", "client_name"]
