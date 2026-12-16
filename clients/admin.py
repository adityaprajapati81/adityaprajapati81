from django.contrib import admin

from .models import Client


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ["business_name", "contact_person", "phone", "city", "status", "created_at"]
    search_fields = ["business_name", "contact_person", "phone"]
    list_filter = ["status"]
