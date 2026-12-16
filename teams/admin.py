from django.contrib import admin

from .models import ShootTeam, TeamMember


class TeamMemberInline(admin.TabularInline):
    model = TeamMember
    extra = 0


@admin.register(ShootTeam)
class ShootTeamAdmin(admin.ModelAdmin):
    list_display = ["id", "plan", "status", "raw_type", "raw_data_at"]
    list_filter = ["status"]
    inlines = [TeamMemberInline]
