from django.db import models

from uploads.models import UploadedFile


class ClientShootData(models.Model):
    """The raw shoot data (a file or a link), sent by:
        source "client"  → the CLIENT, from "My Projects" (Shoot Completed), one per booking
        source "shooter" → a SHOOTER, from their Shoot Team tab or shoot link, one per team

    The logins, businesses, clients, plans and bookings live in the PHP part (MySQL);
    this table only keeps their ids:
        account_id → the business (PHP accounts.id)
        client_id  → the client (PHP client record id)
        booking_id → the shoot booking it belongs to (PHP booking record id)
        plan_id    → the plan of that booking
        team_id    → the shoot team (PHP team record id), for the shooter's data

    It stays here until the admin sends it to an editor (editor_user_id is then filled in),
    and after that too: the client can still change it (Edit / Re-send) and the editor
    always gets the latest version.
    """

    KIND_CHOICES = [("link", "Link"), ("file", "File")]
    SOURCE_CHOICES = [("client", "Client"), ("shooter", "Shooter")]

    account_id = models.IntegerField(db_index=True)
    client_id = models.BigIntegerField(db_index=True)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default="client")
    booking_id = models.BigIntegerField(null=True, blank=True)
    plan_id = models.BigIntegerField(null=True, blank=True)
    team_id = models.BigIntegerField(null=True, blank=True)
    video_count = models.PositiveIntegerField(null=True, blank=True)  # the shooter says how many videos
    client_name = models.CharField(max_length=200, blank=True)  # to recognise it in the Django admin

    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    link = models.URLField(max_length=2000, blank=True)
    uploaded_file = models.ForeignKey(UploadedFile, null=True, blank=True, on_delete=models.SET_NULL)

    sent_by_user_id = models.IntegerField()  # the client's or shooter's login (PHP users.id)
    sent_at = models.DateTimeField(auto_now_add=True)
    changed_at = models.DateTimeField(null=True, blank=True)  # last "Edit / Re-send"

    # Filled in when the admin sends it to an editor
    editor_user_id = models.IntegerField(null=True, blank=True)
    editor_assigned_at = models.DateTimeField(null=True, blank=True)
    # Filled in when the editor clicks "Raw Data Received" (the admin sees it)
    editor_received_at = models.DateTimeField(null=True, blank=True)

    # Filled in when the editor sends the EDITED video and clicks "Edit Done" (the admin sees it).
    # Sending again replaces the old version (an old edited file is deleted).
    edited_kind = models.CharField(max_length=10, choices=KIND_CHOICES, blank=True)
    edited_link = models.URLField(max_length=2000, blank=True)
    edited_file = models.ForeignKey(
        UploadedFile, null=True, blank=True, on_delete=models.SET_NULL, related_name="edited_shoot_data"
    )
    edit_done_at = models.DateTimeField(null=True, blank=True)

    # A secret code that lets the assigned editor download the file from their job page
    download_key = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account_id", "booking_id"],
                condition=models.Q(source="client"),
                name="one_client_shoot_data_per_booking",
            ),
            models.UniqueConstraint(
                fields=["account_id", "team_id"],
                condition=models.Q(source="shooter"),
                name="one_shooter_raw_data_per_team",
            ),
        ]
        ordering = ["-sent_at"]

    def __str__(self):
        return f"Raw data of {self.client_name or self.client_id} (from the {self.source})"

    def material(self, with_key=False):
        """What the website shows: { type: "link", link, ... } or { type: "file", fileName, ... }.

        source "django" + shootDataId tell the website it is saved here (download from here,
        and always show the latest version)."""
        data = {"source": "django", "shootDataId": self.id, "from": self.source}
        if self.video_count:
            data["videoCount"] = self.video_count
        if self.kind == "link":
            data.update({"type": "link", "link": self.link})
            return data
        data.update({
            "type": "file",
            "fileName": self.uploaded_file.original_name if self.uploaded_file else "",
            "fileSize": self.uploaded_file.size if self.uploaded_file else 0,
        })
        if with_key:
            data["downloadKey"] = self.download_key
        return data

    def edited_material(self, with_key=False):
        """The EDITED video the editor sent: { type: "link", link } or { type: "file", fileName, ... },
        or None before "Edit Done". kind "edited" tells the website to download it from
        /shoot-data/<id>/edited-file/."""
        if not self.edit_done_at or not self.edited_kind:
            return None
        data = {"source": "django", "kind": "edited", "shootDataId": self.id}
        if self.edited_kind == "link":
            data.update({"type": "link", "link": self.edited_link})
            return data
        data.update({
            "type": "file",
            "fileName": self.edited_file.original_name if self.edited_file else "",
            "fileSize": self.edited_file.size if self.edited_file else 0,
        })
        if with_key:
            data["downloadKey"] = self.download_key
        return data

    def to_dict(self, with_key=False):
        return {
            "id": self.id,
            "source": self.source,
            "bookingId": self.booking_id,
            "teamId": self.team_id,
            "planId": self.plan_id,
            "clientId": self.client_id,
            "shootData": self.material(with_key),
            "shootDataAt": self.sent_at.isoformat() if self.sent_at else "",
            "shootDataChangedAt": self.changed_at.isoformat() if self.changed_at else "",
            "editorUserId": self.editor_user_id,
            "editorAssignedAt": self.editor_assigned_at.isoformat() if self.editor_assigned_at else "",
            "editorReceivedAt": self.editor_received_at.isoformat() if self.editor_received_at else "",
            "clientName": self.client_name,
            "editedVideo": self.edited_material(with_key),
            "editDoneAt": self.edit_done_at.isoformat() if self.edit_done_at else "",
        }
