from django.db import models


class UploadedFile(models.Model):
    """A file sent by a shooter (raw video) or an editor (edited video).

    The file itself is saved on disk in backend/media/uploads/<year>/<month>/.
    This table only remembers where it is, its original name and its size.
    """

    file = models.FileField(upload_to="uploads/%Y/%m/")
    original_name = models.CharField(max_length=255)  # the name on the sender's computer
    size = models.BigIntegerField()  # in bytes (BigInteger because videos can be > 2 GB)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_name

    def remove(self):
        """Delete the file from the disk AND this row from the database."""
        self.file.delete(save=False)
        self.delete()

    def to_dict(self):
        return {"fileId": self.id, "fileName": self.original_name, "fileSize": self.size}
