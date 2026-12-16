"""
API for clients (Step 1).

    GET    /api/clients/        → list of all clients
    POST   /api/clients/        → add a client
    GET    /api/clients/<id>/   → one client
    PATCH  /api/clients/<id>/   → change some fields of a client (e.g. only "status")
    DELETE /api/clients/<id>/   → delete a client and EVERYTHING of theirs
                                  (plans, booking, team, job, uploaded files)
"""

from django.db import IntegrityError, transaction
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from config.helpers import error, read_json, send
from plans.models import Plan
from uploads.cleanup import delete_plans_and_files

from .models import CLIENT_FIELDS, Client

# Note: @csrf_exempt is needed because there is no login yet.
# When a login is added later, this protection should be turned back on.


def copy_fields(data, client):
    """Copy the fields the frontend sent onto the client (only the allowed ones)."""
    for frontend_name, database_name in CLIENT_FIELDS.items():
        if frontend_name in data:
            value = data[frontend_name]
            setattr(client, database_name, str(value).strip() if value is not None else "")


def save_client(client):
    """Save the client. Returns an error response if the name is taken, otherwise None."""
    if client.business_name == "":
        return error("Business name is required")
    try:
        # transaction.atomic: if the database refuses, only this save is undone
        with transaction.atomic():
            client.save()
    except IntegrityError:
        return error("A client with this business name already exists", 409)
    return None


@csrf_exempt
@require_http_methods(["GET", "POST"])
def client_list(request):
    if request.method == "GET":
        clients = Client.objects.all()
        return send([client.to_dict() for client in clients])

    # POST: add a new client
    client = Client(status="Registered")
    copy_fields(read_json(request), client)
    client.status = "Registered"  # a new client always starts here
    problem = save_client(client)
    if problem:
        return problem
    return send(client.to_dict(), 201)


@csrf_exempt
@require_http_methods(["GET", "PATCH", "DELETE"])
def client_detail(request, client_id):
    client = Client.objects.filter(id=client_id).first()
    if client is None:
        return error("Client not found", 404)

    if request.method == "GET":
        return send(client.to_dict())

    if request.method == "PATCH":
        copy_fields(read_json(request), client)
        problem = save_client(client)
        if problem:
            return problem
        return send(client.to_dict())

    # DELETE
    delete_plans_and_files(Plan.objects.filter(client=client))
    client.delete()
    return send({"deleted": True})
