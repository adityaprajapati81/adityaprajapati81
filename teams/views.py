"""
API for shoot teams and raw data (Step 5).

Admin:
    GET    /api/teams/                         → list of all teams
    POST   /api/teams/                         → save the team of a plan
                                                 { planId, members: [{ name, phone }, ...] }
                                                 (makes the team the first time, otherwise
                                                 replaces the members; the link stays the same)

Shooter (opened from the private link /shoot/<token>):
    GET    /api/teams/shoot/<token>/           → the team
    POST   /api/teams/shoot/<token>/completed/ → the shooter clicked "Shooting Completed"
    POST   /api/teams/shoot/<token>/raw-data/  → the raw data { type: "link", link }
                                                 or { type: "file", fileId }
"""

from django.db import transaction
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from config.helpers import error, make_token, read_json, send
from plans.models import Plan
from uploads.material import read_link_or_file

from .models import ShootTeam, TeamMember


def team_queryset():
    """Teams with everything to_dict() needs, loaded in a few queries."""
    return ShootTeam.objects.select_related("plan", "raw_file").prefetch_related("members")


@csrf_exempt
@require_http_methods(["GET", "POST"])
def team_list(request):
    if request.method == "GET":
        return send([team.to_dict() for team in team_queryset()])

    # POST: save the team of a plan
    data = read_json(request)
    plan = Plan.objects.filter(id=data.get("planId")).first()
    if plan is None:
        return error("Plan not found", 404)

    members = data.get("members") or []
    clean_members = []
    for member in members:
        name = str(member.get("name", "")).strip()
        phone = str(member.get("phone", "")).strip()
        if name == "" or phone == "":
            return error("Every team member needs a name and a phone number")
        clean_members.append((name, phone))
    if not clean_members:
        return error("Add at least one team member")

    # transaction.atomic: either everything below is saved, or nothing is
    with transaction.atomic():
        team, created = ShootTeam.objects.get_or_create(
            plan=plan, defaults={"token": make_token(), "status": "Assigned"}
        )
        team.members.all().delete()
        for name, phone in clean_members:
            TeamMember.objects.create(team=team, name=name, phone=phone)

    return send(team_queryset().get(id=team.id).to_dict(), 201 if created else 200)


def find_team(token):
    return team_queryset().filter(token=token).first()


@csrf_exempt
@require_http_methods(["GET"])
def shooter_team(request, token):
    team = find_team(token)
    if team is None:
        return error("This link is not valid", 404)
    return send(team.to_dict())


@csrf_exempt
@require_http_methods(["POST"])
def shoot_completed(request, token):
    team = find_team(token)
    if team is None:
        return error("This link is not valid", 404)
    if team.status != "Assigned":
        return error("The shoot is already marked as completed", 409)

    team.status = "Shoot Completed"
    team.completed_at = timezone.now()
    team.save()
    return send(team.to_dict())


@csrf_exempt
@require_http_methods(["POST"])
def send_raw_data(request, token):
    team = find_team(token)
    if team is None:
        return error("This link is not valid", 404)
    if team.status == "Assigned":
        return error('Please click "Shooting Completed" first', 409)
    if team.status == "Raw Data Received":
        return error("The raw data was already sent", 409)

    kind, link, uploaded_file, problem = read_link_or_file(read_json(request))
    if problem:
        return error(problem)

    team.status = "Raw Data Received"
    team.raw_type = kind
    team.raw_link = link
    team.raw_file = uploaded_file
    team.raw_data_at = timezone.now()
    team.save()
    return send(team.to_dict())
