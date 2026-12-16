from django.db import models

from config.helpers import date_text


class Notification(models.Model):
    """A message for the admin, e.g. "ABC Cafe approved the plan."."""

    message = models.TextField()
    link = models.CharField(max_length=200, blank=True)  # the page to open, e.g. "/plans"
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]  # newest first

    def __str__(self):
        return self.message

    def to_dict(self):
        return {
            "id": self.id,
            "message": self.message,
            "link": self.link,
            "read": self.read,
            "createdAt": date_text(self.created_at),
        }
