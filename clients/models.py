from django.db import models
from django.db.models.functions import Lower

from config.helpers import date_text


class Client(models.Model):
    """A client business (Step 1)."""

    business_name = models.CharField(max_length=200)
    business_type = models.CharField(max_length=100, blank=True)
    contact_person = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    # Where the client is in the work flow, e.g. "Registered", "Planning", "Completed".
    # The pages set this, so any text is allowed.
    status = models.CharField(max_length=50, default="Registered")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # Two clients can't have the same business name ("ABC Cafe" = "abc cafe").
            # The database itself checks this, so it can never happen by accident.
            models.UniqueConstraint(Lower("business_name"), name="unique_business_name"),
        ]

    def __str__(self):
        return self.business_name

    def to_dict(self):
        """The client as the frontend expects it (camelCase names)."""
        return {
            "id": self.id,
            "businessName": self.business_name,
            "businessType": self.business_type,
            "contactPerson": self.contact_person,
            "phone": self.phone,
            "email": self.email,
            "city": self.city,
            "address": self.address,
            "notes": self.notes,
            "status": self.status,
            "createdAt": date_text(self.created_at),
            "updatedAt": date_text(self.updated_at),
        }


# The frontend's field names and the matching database field names.
# Used when saving a client, so only these fields can be changed.
CLIENT_FIELDS = {
    "businessName": "business_name",
    "businessType": "business_type",
    "contactPerson": "contact_person",
    "phone": "phone",
    "email": "email",
    "city": "city",
    "address": "address",
    "notes": "notes",
    "status": "status",
}
