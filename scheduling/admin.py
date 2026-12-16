from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["id", "plan", "status", "date", "slot_id", "booked_at"]
    list_filter = ["status", "date"]
