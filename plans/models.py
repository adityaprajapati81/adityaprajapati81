from django.db import models

from clients.models import Client
from config.helpers import date_text


class Plan(models.Model):
    """The plan of the work for one client (Step 2), reviewed by the client (Step 3).

    status: "Draft" → "Sent for Review" → "Approved" / "Changes Requested" / "Rejected"
    """

    # on_delete=CASCADE: deleting the client also deletes their plans
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="plans")
    link = models.URLField(max_length=2000)
    status = models.CharField(max_length=50, default="Draft")

    # The private code in the client's review link (/review/plan/<token>).
    # Empty (NULL) until the plan is first sent for review.
    review_token = models.CharField(max_length=64, unique=True, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Plan {self.id} for {self.client}"

    def to_dict(self):
        return {
            "id": self.id,
            "clientId": self.client_id,
            "link": self.link,
            "status": self.status,
            "reviewToken": self.review_token or "",
            "reviewHistory": [item.to_dict() for item in self.review_history.all()],
            "createdAt": date_text(self.created_at),
            "updatedAt": date_text(self.updated_at),
        }


class PlanReviewEvent(models.Model):
    """One line of a plan's history: sent for review, approved, changes requested or rejected."""

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="review_history")
    action = models.CharField(max_length=50)
    comment = models.TextField(blank=True)  # the changes the client asked for
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]  # oldest first

    def to_dict(self):
        return {"action": self.action, "comment": self.comment, "date": date_text(self.date)}
