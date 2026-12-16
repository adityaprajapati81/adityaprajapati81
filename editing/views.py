"""
API for editors and edit jobs (Step 7, 8 and 9).

Admin — editors:
    GET    /api/editors/          → list of editors (sorted by name)
    POST   /api/editors/          → add an editor { name, phone }
    GET    /api/editors/<id>/     → one editor
    DELETE /api/editors/<id>/     → delete an editor (refused if they have jobs)

Admin — jobs:
    GET    /api/jobs/                       → list of all jobs
    POST   /api/jobs/                       → send a team's raw data to an editor
                                              { teamId, editorId } (also used for re-edits)
    POST   /api/jobs/<id>/send-to-client/   → make the client's video link

Editor (opened from the private link /edit/<token>):
    GET    /api/jobs/edit/<token>/               → the job
    POST   /api/jobs/edit/<token>/completed/     → the editor clicked "Work Completed"
    POST   /api/jobs/edit/<token>/edited-video/  → the edited video { type: "link", link }
                                                   or { type: "file", fileId }

Client (opened from the private link /video/<client_token>):
    GET    /api/jobs/video/<client_token>/  → the job with the edited video
    POST   /api/jobs/video/<client_token>/  → the client's answer { decision, comment }
"""

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from config.helpers import error, make_token, read_json, send
from teams.models import ShootTeam
from uploads.material import read_link_or_file

from .models import EditJob, Editor, VideoReview

# The answers a client can give on the edited video
VIDEO_DECISIONS = ["Video Approved", "Video Changes Requested", "Video Rejected"]


# ---------- Editors ----------


@csrf_exempt
@require_http_methods(["GET", "POST"])
def editor_list(request):
    if request.method == "GET":
        return send([editor.to_dict() for editor in Editor.objects.all()])

    # POST: add an editor
    data = read_json(request)
    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    if name == "" or phone == "":
        return error("Name and phone are required")
    try:
        with transaction.atomic():  # if the database refuses, only this is undone
            editor = Editor.objects.create(name=name, phone=phone)
    except IntegrityError:
        return error("An editor with this phone already exists", 409)
    return send(editor.to_dict(), 201)


@csrf_exempt
@require_http_methods(["GET", "DELETE"])
def editor_detail(request, editor_id):
    editor = Editor.objects.filter(id=editor_id).first()
    if editor is None:
        return error("Editor not found", 404)

    if request.method == "GET":
        return send(editor.to_dict())

    # DELETE
    try:
        editor.delete()
    except ProtectedError:
        # on_delete=PROTECT in EditJob stops this
        return error("This editor has jobs and can't be deleted", 409)
    return send({"deleted": True})


# ---------- Jobs ----------


def job_queryset():
    """Jobs with everything to_dict() needs, loaded in a few queries."""
    return EditJob.objects.select_related("team__plan", "edited_file").prefetch_related(
        "video_reviews"
    )


@csrf_exempt
@require_http_methods(["GET", "POST"])
def job_list(request):
    if request.method == "GET":
        return send([job.to_dict() for job in job_queryset()])

    # POST: send a team's raw data to an editor
    data = read_json(request)
    team = ShootTeam.objects.filter(id=data.get("teamId")).first()
    editor = Editor.objects.filter(id=data.get("editorId")).first()
    if team is None:
        return error("Team not found", 404)
    if editor is None:
        return error("Editor not found", 404)
    if team.status != "Raw Data Received":
        return error("The raw data of this shoot hasn't arrived yet", 409)

    job = EditJob.objects.filter(team=team).first()
    if job is None:
        # First time: make a new job with its own private link
        job = EditJob(team=team, token=make_token())
    elif job.status == "Video Approved":
        return error("The client already approved this video", 409)

    # New job OR re-edit: (re)assign the editor. The editor's link stays the same.
    job.editor = editor
    job.status = "Sent to Editor"
    job.sent_at = timezone.now()
    job.save()
    return send(job_queryset().get(id=job.id).to_dict())


@csrf_exempt
@require_http_methods(["POST"])
def send_to_client(request, job_id):
    job = job_queryset().filter(id=job_id).first()
    if job is None:
        return error("Job not found", 404)
    if job.status not in ["Edited Video Received", "Sent to Client"]:
        return error("There is no new edited video to send", 409)

    if not job.client_token:
        job.client_token = make_token()  # the client's link is made only the first time
    job.status = "Sent to Client"
    job.sent_to_client_at = timezone.now()
    job.save()
    return send(job.to_dict())


# ---------- Editor's pages ----------


def find_job(token):
    return job_queryset().filter(token=token).first()


@csrf_exempt
@require_http_methods(["GET"])
def editor_job(request, token):
    job = find_job(token)
    if job is None:
        return error("This link is not valid", 404)
    return send(job.to_dict())


@csrf_exempt
@require_http_methods(["POST"])
def work_completed(request, token):
    job = find_job(token)
    if job is None:
        return error("This link is not valid", 404)
    if job.status != "Sent to Editor":
        return error("This work is already marked as completed", 409)

    job.status = "Work Completed"
    job.completed_at = timezone.now()
    job.save()
    return send(job.to_dict())


@csrf_exempt
@require_http_methods(["POST"])
def send_edited_video(request, token):
    job = find_job(token)
    if job is None:
        return error("This link is not valid", 404)
    if job.status != "Work Completed":
        return error('Please click "Work Completed" first', 409)

    kind, link, uploaded_file, problem = read_link_or_file(read_json(request))
    if problem:
        return error(problem)

    old_file = job.edited_file  # the previous version's file (for a re-edit)

    job.status = "Edited Video Received"
    job.edited_type = kind
    job.edited_link = link
    job.edited_file = uploaded_file
    job.edited_at = timezone.now()
    job.save()

    # The old version is replaced, so its file is no longer needed
    if old_file and old_file != uploaded_file:
        old_file.remove()

    return send(job.to_dict())


# ---------- Client's video page ----------


@csrf_exempt
@require_http_methods(["GET", "POST"])
def video_review(request, client_token):
    job = job_queryset().filter(client_token=client_token).first()
    if job is None:
        return error("This link is not valid", 404)

    if request.method == "GET":
        return send(job.to_dict())

    # POST: the client's answer
    if job.status != "Sent to Client":
        return error("This video has already been answered", 409)

    data = read_json(request)
    decision = data.get("decision")
    comment = str(data.get("comment", "")).strip()
    if decision not in VIDEO_DECISIONS:
        return error("Unknown decision")
    if decision == "Video Changes Requested" and comment == "":
        return error("Please write the changes you want")

    job.status = decision
    job.save()
    VideoReview.objects.create(job=job, decision=decision, comment=comment)
    return send(job_queryset().get(id=job.id).to_dict())
