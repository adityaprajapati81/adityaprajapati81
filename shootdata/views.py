"""
API for the RAW SHOOT DATA (a file or a link), sent by:
  - the CLIENT, from "My Projects" (Shoot Completed)
  - a SHOOTER, from their Shoot Team tab or their shoot link

Every request needs a login (the login code from the PHP part, see config/php_auth.py).

    GET    /api/shoot-data/                     → the raw data this person may see:
                                                  admin   → all of the business
                                                  client  → their own (not the shooter's)
                                                  shooter → what their teams sent
                                                  editor  → what was sent to them
    POST   /api/shoot-data/                     → send the raw data (form data):
                                                  client:  bookingId
                                                  shooter: teamId, videoCount
                                                  both:    type ("link" or "file"),
                                                           link  or  file  (for "file" with no
                                                           new file chosen, the old one is kept),
                                                           clientName (for the Django admin)
                                                  Sending again replaces what was sent before,
                                                  also after it went to an editor (the editor
                                                  then gets the new version).
    DELETE /api/shoot-data/?clientId=5          → admin: delete a client's raw data (+ files)
    POST   /api/shoot-data/<id>/assign-editor/  → admin: { editorUserId } it was sent to an editor
    POST   /api/shoot-data/<id>/received/       → editor: "Raw Data Received" (the admin sees it)
    POST   /api/shoot-data/<id>/edited/         → editor: "Edit Done" with the EDITED video (form data:
                                                  type "link" or "file", link or file; for "file" with
                                                  no new file chosen, the old edited file is kept).
                                                  Sending again replaces the old version.
    GET    /api/shoot-data/<id>/edited-file/    → download the edited file (same rules as /file/)
    GET    /api/shoot-data/<id>/file/           → download the file (?auth=<login code> or
                                                  ?key=<download key> for the editor's page)
"""

import os
import secrets
import tempfile
import zipfile

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Q
from django.core.files import File
from django.http import FileResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from config.helpers import error, read_json, send
from config.php_auth import PhpUnavailable, ask_php, login_code, who_is
from uploads.models import UploadedFile

from .models import ClientShootData

PHP_DOWN = "The login server can't be reached right now. Please try again in a minute."


def _me_or_error(request):
    """(me, None) for a logged-in person, or (None, error response)."""
    try:
        me = who_is(request)
    except PhpUnavailable:
        return None, error(PHP_DOWN, 503)
    if not me:
        return None, error("Please log in.", 401)
    return me, None


def _account_id(me):
    return int(me["account"]["id"])


def _role(me):
    return me["user"]["role"]


def _php_list(request, collection):
    """The records of one PHP list that this person may see (e.g. a shooter's own teams)."""
    status, records = ask_php(f"/records/{collection}", login_code(request))
    return records if status == 200 and isinstance(records, list) else []


def _my_team_ids(request, me):
    """A shooter's teams (from PHP: only the shoots they are assigned to)."""
    my_id = int(me["user"]["id"])
    return {
        int(t.get("id") or 0)
        for t in _php_list(request, "teams")
        if my_id in [int(x) for x in (t.get("shooterIds") or [])]
    }


def _my_job_links(request, me):
    """An editor's editing jobs (from PHP: only the jobs the admin sent to THEM) →
    (team ids, plan ids). The raw data of those shoots is theirs to see, even if Django was
    not told about the editor (e.g. it wasn't running when the admin clicked Send)."""
    my_id = int(me["user"]["id"])
    teams, plans = set(), set()
    for job in _php_list(request, "editJobs"):
        if int(job.get("editorId") or 0) != my_id:
            continue
        if job.get("teamId") not in (None, ""):
            try:
                teams.add(int(job["teamId"]))
            except (TypeError, ValueError):
                pass
        if job.get("planId") not in (None, ""):
            try:
                plans.add(int(job["planId"]))
            except (TypeError, ValueError):
                pass
    return teams, plans


def _editor_items(request, me, items):
    """The raw data an editor may see: sent to them, or belonging to one of their jobs."""
    teams, plans = _my_job_links(request, me)
    return items.filter(
        Q(editor_user_id=int(me["user"]["id"])) | Q(team_id__in=teams) | Q(plan_id__in=plans)
    )


def _is_editors(request, me, item):
    """true if this raw data is this editor's (sent to them, or one of their jobs)."""
    if _role(me) != "editor":
        return False
    if item.editor_user_id == int(me["user"]["id"]):
        return True
    teams, plans = _my_job_links(request, me)
    return item.team_id in teams or item.plan_id in plans


@csrf_exempt
@require_http_methods(["GET", "POST", "DELETE"])
def shoot_data_list(request):
    me, problem = _me_or_error(request)
    if problem:
        return problem

    try:
        if request.method == "POST":
            if _role(me) == "client":
                return _client_sends(request, me)
            if _role(me) == "shooter":
                return _shooter_sends(request, me)
            return error("Only the client or the shooter can send the raw data here.", 403)
        if request.method == "DELETE":
            return _delete_for_client(request, me)

        items = ClientShootData.objects.filter(account_id=_account_id(me)).select_related("uploaded_file")
        role = _role(me)
        if role == "admin":
            return send([item.to_dict(with_key=True) for item in items])
        if role == "client":
            items = items.filter(source="client", client_id=int(me["user"].get("clientId") or 0))
            return send([item.to_dict() for item in items])
        if role == "shooter":
            items = items.filter(source="shooter", team_id__in=_my_team_ids(request, me))
            return send([item.to_dict() for item in items])
        if role == "editor":
            items = _editor_items(request, me, items)
            return send([item.to_dict(with_key=True) for item in items])
        return send([])
    except PhpUnavailable:
        return error(PHP_DOWN, 503)


def _incoming_upload(request):
    """The uploaded file of the form, or None.

    A FOLDER comes as many "files" (+ "paths": each file's place inside the folder, in the
    same order, and "folderName"). It is packed into ONE .zip file (not compressed: videos
    don't get smaller), so it is saved, shown and downloaded like a single file."""
    files = request.FILES.getlist("files")
    if not files:
        return request.FILES.get("file")

    paths = request.POST.getlist("paths")
    folder = os.path.basename(str(request.POST.get("folderName", "")).strip().strip("/\\")) or "folder"
    tmp = tempfile.NamedTemporaryFile(suffix=".zip")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        used = set()
        for index, upload in enumerate(files):
            raw = paths[index] if index < len(paths) and paths[index] else upload.name
            # keep the folders inside, but never ".." or an absolute path
            parts = [p for p in str(raw).replace("\\", "/").split("/") if p not in ("", ".", "..")]
            name = "/".join(parts) or f"file-{index + 1}"
            while name in used:
                name = "copy-" + name
            used.add(name)
            with zf.open(name, "w", force_zip64=True) as target:
                for chunk in upload.chunks():
                    target.write(chunk)
    tmp.seek(0)
    zipped = File(tmp, name=f"{folder}.zip")
    zipped.size = os.path.getsize(tmp.name)
    return zipped


def _read_material(request, existing):
    """(kind, link, new file, problem) from the form: a link, or a file (or keep the old file)."""
    kind = request.POST.get("type")
    if kind == "link":
        link = request.POST.get("link", "").strip()
        try:
            URLValidator(schemes=["http", "https"])(link)
        except ValidationError:
            return None, "", None, "Paste a full link starting with http:// or https://"
        return "link", link, None, None
    if kind == "file":
        incoming = _incoming_upload(request)
        keeps_old_file = existing is not None and existing.kind == "file" and existing.uploaded_file_id
        if incoming is None and not keeps_old_file:
            return None, "", None, "Choose a file to upload"
        return "file", "", incoming, None
    return None, "", None, "Send a link or a file"


def _save(request, me, item, existing, kind, link, incoming):
    """Save the link or file on the item (new or existing). Replaced files are deleted."""
    with transaction.atomic():
        old_file = existing.uploaded_file if existing else None
        item.client_name = str(request.POST.get("clientName", ""))[:200] or item.client_name
        item.sent_by_user_id = int(me["user"]["id"])
        item.kind = kind
        item.link = link
        if kind == "file" and incoming is not None:
            item.uploaded_file = UploadedFile.objects.create(
                file=incoming, original_name=incoming.name, size=incoming.size
            )
        elif kind == "link":
            item.uploaded_file = None
        if existing:
            item.changed_at = timezone.now()
        item.save()

    if old_file is not None and old_file.id != item.uploaded_file_id:
        old_file.remove()
    return send(item.to_dict(), 200 if existing else 201)


def _client_sends(request, me):
    try:
        booking_id = int(request.POST.get("bookingId", ""))
    except ValueError:
        return error("Which shoot is this for?")

    client_id = int(me["user"].get("clientId") or 0)
    booking = next(
        (
            b
            for b in _php_list(request, "bookings")
            if int(b.get("id") or 0) == booking_id and int(b.get("clientId") or 0) == client_id
        ),
        None,
    )
    if booking is None:
        return error("This shoot was not found.", 404)
    if booking.get("status") != "Booked":
        return error("Book your shoot first.", 409)

    account_id = _account_id(me)
    existing = ClientShootData.objects.filter(account_id=account_id, source="client", booking_id=booking_id).first()
    kind, link, incoming, problem = _read_material(request, existing)
    if problem:
        return error(problem)

    item = existing or ClientShootData(
        account_id=account_id, source="client", booking_id=booking_id, download_key=secrets.token_urlsafe(24)
    )
    item.client_id = client_id
    item.plan_id = booking.get("planId")
    return _save(request, me, item, existing, kind, link, incoming)


def _shooter_sends(request, me):
    try:
        team_id = int(request.POST.get("teamId", ""))
    except ValueError:
        return error("Which shoot is this for?")

    my_id = int(me["user"]["id"])
    team = next(
        (
            t
            for t in _php_list(request, "teams")
            if int(t.get("id") or 0) == team_id and my_id in [int(x) for x in (t.get("shooterIds") or [])]
        ),
        None,
    )
    if team is None:
        return error("This shoot was not found, or you are not in its team.", 404)

    try:
        video_count = int(request.POST.get("videoCount", ""))
    except ValueError:
        video_count = 0
    if video_count < 1:
        return error("Enter the number of videos (1 or more)")

    account_id = _account_id(me)
    existing = ClientShootData.objects.filter(account_id=account_id, source="shooter", team_id=team_id).first()
    kind, link, incoming, problem = _read_material(request, existing)
    if problem:
        return error(problem)

    item = existing or ClientShootData(
        account_id=account_id, source="shooter", team_id=team_id, download_key=secrets.token_urlsafe(24)
    )
    item.client_id = int(team.get("clientId") or 0)
    item.plan_id = team.get("planId")
    item.video_count = video_count
    return _save(request, me, item, existing, kind, link, incoming)


def _delete_for_client(request, me):
    if _role(me) != "admin":
        return error("Only the admin can delete.", 403)
    try:
        client_id = int(request.GET.get("clientId", ""))
    except ValueError:
        return error("Which client?")
    items = ClientShootData.objects.filter(account_id=_account_id(me), client_id=client_id)
    for item in items:
        if item.uploaded_file:
            item.uploaded_file.remove()
    items.delete()
    return send({"ok": True})


@csrf_exempt
@require_http_methods(["POST"])
def assign_editor(request, item_id):
    me, problem = _me_or_error(request)
    if problem:
        return problem
    if _role(me) != "admin":
        return error("Only the admin can send work to an editor.", 403)

    item = ClientShootData.objects.filter(id=item_id, account_id=_account_id(me)).first()
    if item is None:
        return error("This raw data was not found.", 404)
    try:
        editor_user_id = int(read_json(request).get("editorUserId"))
    except (TypeError, ValueError):
        return error("Choose an editor")

    if item.editor_user_id != editor_user_id:
        item.editor_received_at = None  # another editor: they still have to confirm it
    item.editor_user_id = editor_user_id
    item.editor_assigned_at = timezone.now()
    item.save(update_fields=["editor_user_id", "editor_assigned_at", "editor_received_at"])
    return send(item.to_dict(with_key=True))


@csrf_exempt
@require_http_methods(["POST"])
def mark_received(request, item_id):
    """The editor it was sent to clicked "Raw Data Received"."""
    me, problem = _me_or_error(request)
    if problem:
        return problem
    item = ClientShootData.objects.filter(id=item_id, account_id=_account_id(me)).first()
    try:
        mine = item is not None and _is_editors(request, me, item)
    except PhpUnavailable:
        return error(PHP_DOWN, 503)
    if not mine:
        return error("This raw data was not sent to you.", 404)
    if item.editor_user_id != int(me["user"]["id"]):
        # Django wasn't told when the admin sent it: it's this editor's now
        item.editor_user_id = int(me["user"]["id"])
        item.editor_assigned_at = item.editor_assigned_at or timezone.now()
        item.save(update_fields=["editor_user_id", "editor_assigned_at"])
    if item.editor_received_at is None:
        item.editor_received_at = timezone.now()
        item.save(update_fields=["editor_received_at"])
    return send(item.to_dict(with_key=True))


@csrf_exempt
@require_http_methods(["POST"])
def edit_done(request, item_id):
    """The editor it was sent to sent the EDITED video (a file or a link) and clicked "Edit Done"."""
    me, problem = _me_or_error(request)
    if problem:
        return problem
    item = ClientShootData.objects.filter(id=item_id, account_id=_account_id(me)).first()
    try:
        mine = item is not None and _is_editors(request, me, item)
    except PhpUnavailable:
        return error(PHP_DOWN, 503)
    if not mine:
        return error("This raw data was not sent to you.", 404)
    if item.editor_user_id != int(me["user"]["id"]):
        # Django wasn't told when the admin sent it: it's this editor's now
        item.editor_user_id = int(me["user"]["id"])
        item.editor_assigned_at = item.editor_assigned_at or timezone.now()
        item.save(update_fields=["editor_user_id", "editor_assigned_at"])

    kind = request.POST.get("type")
    incoming = None
    link = ""
    if kind == "link":
        link = request.POST.get("link", "").strip()
        try:
            URLValidator(schemes=["http", "https"])(link)
        except ValidationError:
            return error("Paste a full link starting with http:// or https://")
    elif kind == "file":
        incoming = _incoming_upload(request)
        if incoming is None and not (item.edited_kind == "file" and item.edited_file_id):
            return error("Choose a file to upload")
    else:
        return error("Send a link or a file")

    old_file = item.edited_file
    with transaction.atomic():
        item.edited_kind = kind
        item.edited_link = link
        if kind == "file" and incoming is not None:
            item.edited_file = UploadedFile.objects.create(file=incoming, original_name=incoming.name, size=incoming.size)
        elif kind == "link":
            item.edited_file = None
        if item.editor_received_at is None:
            item.editor_received_at = timezone.now()  # sending the edit means they had the raw data
        item.edit_done_at = timezone.now()
        item.save()
    if old_file is not None and old_file.id != item.edited_file_id:
        old_file.remove()
    return send(item.to_dict(with_key=True))


@require_http_methods(["GET"])
def download_edited(request, item_id):
    return download(request, item_id, edited=True)


@require_http_methods(["GET"])
def download(request, item_id, edited=False):
    item = ClientShootData.objects.filter(id=item_id).select_related("uploaded_file", "edited_file").first()
    stored = None
    if item is not None:
        stored = item.edited_file if edited else (item.uploaded_file if item.kind == "file" else None)
    if stored is None:
        return error("This file could not be found", 404)

    key = request.GET.get("key", "")
    allowed = bool(key) and secrets.compare_digest(key, item.download_key)
    if not allowed:
        me, problem = _me_or_error(request)
        if problem:
            return problem
        same_business = _account_id(me) == item.account_id
        role = _role(me)
        try:
            allowed = same_business and (
                role == "admin"
                or (role == "editor" and _is_editors(request, me, item))
                # the edited video: only the admin and its editor (the admin sends it to the client)
                or (not edited and role == "client" and item.source == "client"
                    and int(me["user"].get("clientId") or 0) == item.client_id)
                or (not edited and role == "shooter" and item.source == "shooter" and item.team_id in _my_team_ids(request, me))
            )
        except PhpUnavailable:
            return error(PHP_DOWN, 503)
    if not allowed:
        return error("Not allowed", 403)

    if not stored.file.storage.exists(stored.file.name):
        return error("This file could not be found", 404)
    return FileResponse(stored.file.open("rb"), as_attachment=True, filename=stored.original_name)
