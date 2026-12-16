"""
API for plans (Step 2) and the client's plan review (Step 3).

Admin:
    GET    /api/plans/                     → list of all plans
    POST   /api/plans/                     → add a plan { clientId, link }
    GET    /api/plans/<id>/                → one plan
    PATCH  /api/plans/<id>/                → change the plan link { link }
    DELETE /api/plans/<id>/                → delete a plan
    POST   /api/plans/<id>/send-for-review/ → make the client's review link and mark it sent

Client (opened from the private link /review/plan/<token>):
    GET    /api/plans/review/<token>/      → the plan
    POST   /api/plans/review/<token>/      → the client's answer { decision, comment }
"""

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from clients.models import Client
from config.helpers import error, make_token, read_json, send
from uploads.cleanup import delete_plans_and_files

from .models import Plan, PlanReviewEvent

# The answers a client can give on a plan
PLAN_DECISIONS = ["Approved", "Changes Requested", "Rejected"]


def is_valid_link(link):
    try:
        URLValidator(schemes=["http", "https"])(link)
        return True
    except ValidationError:
        return False


@csrf_exempt
@require_http_methods(["GET", "POST"])
def plan_list(request):
    if request.method == "GET":
        plans = Plan.objects.prefetch_related("review_history")
        return send([plan.to_dict() for plan in plans])

    # POST: add a plan
    data = read_json(request)
    client = Client.objects.filter(id=data.get("clientId")).first()
    if client is None:
        return error("Client not found", 404)
    link = str(data.get("link", "")).strip()
    if not is_valid_link(link):
        return error("Paste a full link starting with http:// or https://")

    plan = Plan.objects.create(client=client, link=link, status="Draft")
    return send(plan.to_dict(), 201)


@csrf_exempt
@require_http_methods(["GET", "PATCH", "DELETE"])
def plan_detail(request, plan_id):
    plan = Plan.objects.filter(id=plan_id).first()
    if plan is None:
        return error("Plan not found", 404)

    if request.method == "GET":
        return send(plan.to_dict())

    # An approved plan is locked: it can't be changed or deleted
    if plan.status == "Approved":
        return error("This plan is approved and can't be changed", 409)

    if request.method == "PATCH":
        link = str(read_json(request).get("link", "")).strip()
        if not is_valid_link(link):
            return error("Paste a full link starting with http:// or https://")
        plan.link = link
        plan.save()
        return send(plan.to_dict())

    # DELETE
    delete_plans_and_files(Plan.objects.filter(id=plan.id))
    return send({"deleted": True})


@csrf_exempt
@require_http_methods(["POST"])
def send_for_review(request, plan_id):
    plan = Plan.objects.filter(id=plan_id).first()
    if plan is None:
        return error("Plan not found", 404)
    if plan.status == "Approved":
        return error("This plan is already approved", 409)

    if not plan.review_token:
        plan.review_token = make_token()  # the link is made only the first time
    plan.status = "Sent for Review"
    plan.save()
    PlanReviewEvent.objects.create(plan=plan, action="Sent for Review")
    return send(plan.to_dict())


@csrf_exempt
@require_http_methods(["GET", "POST"])
def plan_review(request, token):
    plan = Plan.objects.filter(review_token=token).first()
    if plan is None:
        return error("This link is not valid", 404)

    if request.method == "GET":
        return send(plan.to_dict())

    # POST: the client's answer
    if plan.status != "Sent for Review":
        return error("This plan has already been answered", 409)

    data = read_json(request)
    decision = data.get("decision")
    comment = str(data.get("comment", "")).strip()
    if decision not in PLAN_DECISIONS:
        return error("Unknown decision")
    if decision == "Changes Requested" and comment == "":
        return error("Please write the changes you want")

    plan.status = decision
    plan.save()
    PlanReviewEvent.objects.create(plan=plan, action=decision, comment=comment)
    return send(plan.to_dict())
