from django.db import models

from config.helpers import date_text
from plans.models import Plan
from uploads.models import UploadedFile


class ShootTeam(models.Model):
    """The people sent to do one client's shoot (Step 5), and the raw data they send.

    status "Assigned"          → the team is saved, the shoot hasn't happened yet
    status "Shoot Completed"   → the shooter clicked "Shooting Completed"
    status "Raw Data Received" → the shooter sent the file or link
    """

    plan = models.OneToOneField(Plan, on_delete=models.CASCADE, related_name="team")
    token = models.CharField(max_length=64, unique=True)  # code in the link /shoot/<token>
    status = models.CharField(max_length=30, default="Assigned")
    completed_at = models.DateTimeField(null=True, blank=True)

    # The raw data: EITHER a link OR an uploaded file
    raw_type = models.CharField(max_length=10, blank=True)  # "link", "file" or "" (not sent yet)
    raw_link = models.URLField(max_length=2000, blank=True)
    # SET_NULL: if the file row is deleted, the team stays (raw_file just becomes empty)
    raw_file = models.ForeignKey(
        UploadedFile, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    raw_data_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Team for {self.plan.client}"

    def raw_data_dict(self):
        """{ type: "link", link } or { type: "file", fileId, fileName, fileSize } or None."""
        if self.raw_type == "link":
            return {"type": "link", "link": self.raw_link}
        if self.raw_type == "file" and self.raw_file:
            return {"type": "file", **self.raw_file.to_dict()}
        return None

    def to_dict(self):
        return {
            "id": self.id,
            "planId": self.plan_id,
            "clientId": self.plan.client_id,
            "members": [member.to_dict() for member in self.members.all()],
            "token": self.token,
            "status": self.status,
            "completedAt": date_text(self.completed_at),
            "rawData": self.raw_data_dict(),
            "rawDataAt": date_text(self.raw_data_at),
            "createdAt": date_text(self.created_at),
        }


class TeamMember(models.Model):
    """One shooter in a team."""

    team = models.ForeignKey(ShootTeam, on_delete=models.CASCADE, related_name="members")
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name

    def to_dict(self):
        return {"name": self.name, "phone": self.phone}
