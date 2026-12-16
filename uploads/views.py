"""
API for uploaded files (raw videos and edited videos).

    POST /api/files/                 → upload one file (form field name: "file")
                                       returns { fileId, fileName, fileSize }
    GET  /api/files/<id>/download/   → download the file with its original name

How it is used: the frontend first uploads the file here, gets back its fileId,
then sends { type: "file", fileId } as the raw data or the edited video.
"""

from django.http import FileResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from config.helpers import error, send

from .models import UploadedFile


@csrf_exempt
@require_http_methods(["POST"])
def upload_file(request):
    incoming = request.FILES.get("file")
    if incoming is None:
        return error("Choose a file to upload")

    uploaded = UploadedFile.objects.create(
        file=incoming, original_name=incoming.name, size=incoming.size
    )
    return send(uploaded.to_dict(), 201)


@require_http_methods(["GET"])
def download_file(request, file_id):
    uploaded = UploadedFile.objects.filter(id=file_id).first()
    if uploaded is None or not uploaded.file.storage.exists(uploaded.file.name):
        return error("This file could not be found", 404)

    # as_attachment=True → the browser downloads it instead of opening it
    return FileResponse(
        uploaded.file.open("rb"), as_attachment=True, filename=uploaded.original_name
    )
