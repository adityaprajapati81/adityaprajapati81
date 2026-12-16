"""
API for shoot bookings (Step 4).

Admin:
    GET    /api/bookings/              → list of all bookings
    POST   /api/bookings/              → make the booking link for a plan { planId }
                                         (returns the existing one if it was already made)
    POST   /api/bookings/<id>/cancel/  → cancel a booking (the slot becomes free again)

Client (opened from the private link /book/<token>):
    GET    /api/bookings/book/<token>/ → the booking
    POST   /api/bookings/book/<token>/ → book a date + slot { date: "2026-12-14", slotId: "slot1" }
                                         409 if someone else already took the slot
"""

from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from config.helpers import error, make_token, read_json, send
from plans.models import Plan

from .models import Booking


@csrf_exempt
@require_http_methods(["GET", "POST"])
def booking_list(request):
    if request.method == "GET":
        bookings = Booking.objects.select_related("plan")
        return send([booking.to_dict() for booking in bookings])

    # POST: make the booking link for a plan
    plan = Plan.objects.filter(id=read_json(request).get("planId")).first()
    if plan is None:
        return error("Plan not found", 404)
    if plan.status != "Approved":
        return error("Only an approved plan can be scheduled", 409)

    # get_or_create: returns the existing booking, or makes a new one
    booking, created = Booking.objects.get_or_create(
        plan=plan, defaults={"token": make_token(), "status": "Link Sent"}
    )
    return send(booking.to_dict(), 201 if created else 200)


@csrf_exempt
@require_http_methods(["POST"])
def cancel_booking(request, booking_id):
    booking = Booking.objects.filter(id=booking_id).first()
    if booking is None:
        return error("Booking not found", 404)

    booking.status = "Link Sent"
    booking.date = None
    booking.slot_id = ""
    booking.booked_at = None
    booking.save()
    return send(booking.to_dict())


@csrf_exempt
@require_http_methods(["GET", "POST"])
def book_slot(request, token):
    booking = Booking.objects.filter(token=token).first()
    if booking is None:
        return error("This link is not valid", 404)

    if request.method == "GET":
        return send(booking.to_dict())

    # POST: the client picks a date + slot
    if booking.status == "Booked":
        return error("This shoot is already booked", 409)

    data = read_json(request)
    slot_id = str(data.get("slotId", "")).strip()
    try:
        shoot_date = date.fromisoformat(str(data.get("date", "")))
    except ValueError:
        return error("Please pick a date")
    if slot_id == "":
        return error("Please pick a time slot")
    if shoot_date < timezone.localdate():
        return error("This date is in the past")

    booking.status = "Booked"
    booking.date = shoot_date
    booking.slot_id = slot_id
    booking.booked_at = timezone.now()
    try:
        with transaction.atomic():  # if the database refuses, only this save is undone
            booking.save()
    except IntegrityError:
        # The database refused: another client has this date + slot
        return error("This slot was just booked by someone else", 409)
    return send(booking.to_dict())
