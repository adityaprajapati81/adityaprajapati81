from django.db import models
from django.db.models import Q

from config.helpers import date_text
from plans.models import Plan


class Booking(models.Model):
    """The shoot booking of one approved plan (Step 4).

    status "Link Sent" → the admin sent the booking link, the client hasn't picked yet
    status "Booked"    → the client picked a date + time slot

    The time slots themselves (slot1, slot2, ...) are listed in the frontend,
    in src/services/scheduleService.js (TIME_SLOTS).
    """

    # OneToOne: a plan has at most one booking. Deleting the plan deletes the booking.
    plan = models.OneToOneField(Plan, on_delete=models.CASCADE, related_name="booking")
    token = models.CharField(max_length=64, unique=True)  # code in the link /book/<token>
    status = models.CharField(max_length=20, default="Link Sent")
    date = models.DateField(null=True, blank=True)  # empty until the client books
    slot_id = models.CharField(max_length=20, blank=True)  # e.g. "slot1"
    created_at = models.DateTimeField(auto_now_add=True)
    booked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # The same date + slot can be "Booked" only once.
            # Even if two clients click "Confirm" at the same moment, the database
            # accepts only one of them.
            models.UniqueConstraint(
                fields=["date", "slot_id"],
                condition=Q(status="Booked"),
                name="one_booking_per_slot",
            ),
        ]

    def __str__(self):
        return f"Booking for {self.plan.client}"

    def to_dict(self):
        return {
            "id": self.id,
            "planId": self.plan_id,
            "clientId": self.plan.client_id,
            "token": self.token,
            "status": self.status,
            "date": date_text(self.date),  # "YYYY-MM-DD" or ""
            "slotId": self.slot_id,
            "createdAt": date_text(self.created_at),
            "bookedAt": date_text(self.booked_at),
        }
