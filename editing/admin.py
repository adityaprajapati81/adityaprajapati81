from django.contrib import admin

from .models import EditJob, Editor, VideoReview


@admin.register(Editor)
class EditorAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "created_at"]
    search_fields = ["name", "phone"]


class VideoReviewInline(admin.TabularInline):
    model = VideoReview
    extra = 0


@admin.register(EditJob)
class EditJobAdmin(admin.ModelAdmin):
    list_display = ["id", "team", "editor", "status", "sent_at", "edited_at"]
    list_filter = ["status", "editor"]
    inlines = [VideoReviewInline]
