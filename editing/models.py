from django.db import models

from config.helpers import date_text
from teams.models import ShootTeam
from uploads.models import UploadedFile


class Editor(models.Model):
    """A person who edits the videos (Step 7)."""

    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, unique=True)  # two editors can't share a phone
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone,
            "createdAt": date_text(self.created_at),
        }


class EditJob(models.Model):
    """One client's raw data sent to one editor (Step 7), the edited video (Step 8)
    and the client's answer on it (Step 9).

    status:
      "Sent to Editor" → "Work Completed" → "Edited Video Received" → "Sent to Client"
      → "Video Approved" / "Video Changes Requested" / "Video Rejected"
    After Changes or Reject, the admin sends the same job to an editor again.
    """

    # One job per team. Deleting the team (or its plan or client) deletes the job.
    team = models.OneToOneField(ShootTeam, on_delete=models.CASCADE, related_name="job")
    # PROTECT: an editor who has jobs can't be deleted
    editor = models.ForeignKey(Editor, on_delete=models.PROTECT, related_name="jobs")

    token = models.CharField(max_length=64, unique=True)  # code in the editor's link /edit/<token>
    status = models.CharField(max_length=30, default="Sent to Editor")
    sent_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # The edited video: EITHER a link OR an uploaded file
    edited_type = models.CharField(max_length=10, blank=True)  # "link", "file" or ""
    edited_link = models.URLField(max_length=2000, blank=True)
    edited_file = models.ForeignKey(
        UploadedFile, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    edited_at = models.DateTimeField(null=True, blank=True)

    # The code in the client's video link (/video/<client_token>), made the first time
    # the admin sends the video to the client
    client_token = models.CharField(max_length=64, unique=True, null=True, blank=True)
    sent_to_client_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Job {self.id} ({self.editor})"

    def edited_video_dict(self):
        if self.edited_type == "link":
            return {"type": "link", "link": self.edited_link}
        if self.edited_type == "file" and self.edited_file:
            return {"type": "file", **self.edited_file.to_dict()}
        return None

    def to_dict(self):
        return {
            "id": self.id,
            "teamId": self.team_id,
            "planId": self.team.plan_id,
            "clientId": self.team.plan.client_id,
            "editorId": self.editor_id,
            "token": self.token,
            "status": self.status,
            "sentAt": date_text(self.sent_at),
            "completedAt": date_text(self.completed_at),
            "editedVideo": self.edited_video_dict(),
            "editedAt": date_text(self.edited_at),
            "clientToken": self.client_token or "",
            "sentToClientAt": date_text(self.sent_to_client_at),
            "videoReviews": [review.to_dict() for review in self.video_reviews.all()],
        }


class VideoReview(models.Model):
    """One answer of the client on the edited video (Step 9)."""

    job = models.ForeignKey(EditJob, on_delete=models.CASCADE, related_name="video_reviews")
    decision = models.CharField(max_length=30)
    comment = models.TextField(blank=True)
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]  # oldest first

    def to_dict(self):
        return {"decision": self.decision, "comment": self.comment, "date": date_text(self.date)}
