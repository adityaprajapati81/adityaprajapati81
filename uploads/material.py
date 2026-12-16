"""
Reading "a link OR a file" sent by a shooter (raw data) or an editor (edited video).

The frontend sends one of these:
    { "type": "link", "link": "https://..." }
    { "type": "file", "fileId": 12 }      ← the file was uploaded first, to /api/files/
"""

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from .models import UploadedFile


def read_link_or_file(data):
    """Returns (kind, link, uploaded_file, problem).

    kind is "link" or "file". If something is wrong, problem is the error message.
    """
    kind = data.get("type")

    if kind == "link":
        link = str(data.get("link", "")).strip()
        try:
            URLValidator(schemes=["http", "https"])(link)
        except ValidationError:
            return None, "", None, "Paste a full link starting with http:// or https://"
        return "link", link, None, None

    if kind == "file":
        uploaded_file = UploadedFile.objects.filter(id=data.get("fileId")).first()
        if uploaded_file is None:
            return None, "", None, "The uploaded file was not found. Please upload it again."
        return "file", "", uploaded_file, None

    return None, "", None, "Send a link or a file"
