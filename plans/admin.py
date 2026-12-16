from django.contrib import admin

from .models import Plan, PlanReviewEvent


class PlanReviewEventInline(admin.TabularInline):
    model = PlanReviewEvent
    extra = 0


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ["id", "client", "status", "created_at"]
    list_filter = ["status"]
    inlines = [PlanReviewEventInline]
