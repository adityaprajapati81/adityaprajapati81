"""
Tests for the client's shoot data (Shoot Completed + file or link).

Run them with:   python manage.py test shootdata
The PHP part (logins) is replaced by a fake here, so PHP doesn't need to be running.
"""

import shutil
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from config import php_auth

from .models import ClientShootData

TEST_MEDIA = tempfile.mkdtemp()

# The fake logins: login code → who it is
PEOPLE = {
    "admin": {"user": {"id": 1, "role": "admin", "clientId": None}, "account": {"id": 10}},
    "client": {"user": {"id": 2, "role": "client", "clientId": 50}, "account": {"id": 10}},
    "other-client": {"user": {"id": 3, "role": "client", "clientId": 51}, "account": {"id": 10}},
    "editor": {"user": {"id": 4, "role": "editor", "clientId": None}, "account": {"id": 10}},
    "shooter": {"user": {"id": 5, "role": "shooter", "clientId": None}, "account": {"id": 10}},
    "other-shooter": {"user": {"id": 6, "role": "shooter", "clientId": None}, "account": {"id": 10}},
}
# The teams each shooter sees in PHP
TEAMS = {
    "shooter": [{"id": 900, "planId": 600, "clientId": 50, "shooterIds": [5]}],
    "other-shooter": [],
}
# The bookings each client sees in PHP
BOOKINGS = {
    "client": [{"id": 700, "planId": 600, "clientId": 50, "status": "Booked"}],
    "other-client": [],
}


def fake_php(path, code):
    if path == "/auth/me":
        return (200, PEOPLE[code]) if code in PEOPLE else (401, {"error": "Please log in."})
    if path == "/records/bookings":
        return 200, BOOKINGS.get(code, [])
    if path == "/records/teams":
        return 200, TEAMS.get(code, [])
    return 404, None


@override_settings(MEDIA_ROOT=TEST_MEDIA)
@mock.patch("shootdata.views.ask_php", side_effect=fake_php)
@mock.patch("config.php_auth.ask_php", side_effect=fake_php)
class ShootDataTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    def setUp(self):
        php_auth._CACHE.clear()

    def as_(self, who):
        return {"HTTP_X_AUTH_TOKEN": who}

    def send(self, who, data):
        return self.client.post("/api/shoot-data/", data, **self.as_(who))

    def test_needs_login(self, *_):
        self.assertEqual(self.client.get("/api/shoot-data/").status_code, 401)

    def test_client_sends_link_then_file_and_admin_sees_it(self, *_):
        r = self.send("client", {"bookingId": 700, "type": "link", "link": "https://drive.google.com/x"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["shootData"]["type"], "link")
        self.assertEqual(r.json()["shootData"]["link"], "https://drive.google.com/x")
        self.assertEqual(r.json()["shootData"]["source"], "django")

        # Re-send as a file: replaces the link
        r = self.send("client", {"bookingId": 700, "type": "file", "file": SimpleUploadedFile("shoot.mp4", b"abc")})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(ClientShootData.objects.count(), 1)
        self.assertTrue(r.json()["shootDataChangedAt"])
        self.assertNotIn("downloadKey", r.json()["shootData"])

        admin_list = self.client.get("/api/shoot-data/", **self.as_("admin")).json()
        self.assertEqual(len(admin_list), 1)
        self.assertEqual(admin_list[0]["shootData"]["fileName"], "shoot.mp4")
        self.assertIn("downloadKey", admin_list[0]["shootData"])

        # Another client sees nothing and can't download
        self.assertEqual(self.client.get("/api/shoot-data/", **self.as_("other-client")).json(), [])
        item_id = admin_list[0]["id"]
        self.assertEqual(self.client.get(f"/api/shoot-data/{item_id}/file/?auth=other-client").status_code, 403)
        # The client and the admin can
        self.assertEqual(self.client.get(f"/api/shoot-data/{item_id}/file/?auth=client").status_code, 200)
        self.assertEqual(self.client.get(f"/api/shoot-data/{item_id}/file/?auth=admin").status_code, 200)

    def test_only_own_booked_shoot(self, *_):
        r = self.send("other-client", {"bookingId": 700, "type": "link", "link": "https://x.com/a"})
        self.assertEqual(r.status_code, 404)
        r = self.send("admin", {"bookingId": 700, "type": "link", "link": "https://x.com/a"})
        self.assertEqual(r.status_code, 403)
        r = self.send("client", {"bookingId": 700, "type": "link", "link": "not a link"})
        self.assertEqual(r.status_code, 400)

    def test_editor_gets_it_and_client_can_still_change_it(self, *_):
        self.send("client", {"bookingId": 700, "type": "file", "file": SimpleUploadedFile("s.mp4", b"abc")})
        item = ClientShootData.objects.get()

        # Only the admin assigns the editor
        r = self.client.post(f"/api/shoot-data/{item.id}/assign-editor/", {"editorUserId": 4},
                             content_type="application/json", **self.as_("client"))
        self.assertEqual(r.status_code, 403)
        r = self.client.post(f"/api/shoot-data/{item.id}/assign-editor/", {"editorUserId": 4},
                             content_type="application/json", **self.as_("admin"))
        self.assertEqual(r.status_code, 200)
        key = r.json()["shootData"]["downloadKey"]

        # The editor sees it and can download it (logged in, or with the key)
        self.assertEqual(len(self.client.get("/api/shoot-data/", **self.as_("editor")).json()), 1)
        self.assertEqual(self.client.get(f"/api/shoot-data/{item.id}/file/?auth=editor").status_code, 200)
        self.assertEqual(self.client.get(f"/api/shoot-data/{item.id}/file/?key={key}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/shoot-data/{item.id}/file/?key=wrong").status_code, 401)

        # The editor confirms "Raw Data Received" (only them)
        r = self.client.post(f"/api/shoot-data/{item.id}/received/", **self.as_("other-client"))
        self.assertEqual(r.status_code, 404)
        r = self.client.post(f"/api/shoot-data/{item.id}/received/", **self.as_("editor"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["editorReceivedAt"])
        admin_list = self.client.get("/api/shoot-data/", **self.as_("admin")).json()
        self.assertTrue(admin_list[0]["editorReceivedAt"])

        # The client can still change it: the editor keeps access, with the same key
        r = self.send("client", {"bookingId": 700, "type": "file", "file": SimpleUploadedFile("new.mp4", b"xyz")})
        self.assertEqual(r.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.editor_user_id, 4)
        response = self.client.get(f"/api/shoot-data/{item.id}/file/?key={key}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"xyz")
        editor_list = self.client.get("/api/shoot-data/", **self.as_("editor")).json()
        self.assertEqual(editor_list[0]["shootData"]["fileName"], "new.mp4")

    def test_admin_deletes_client_data(self, *_):
        self.send("client", {"bookingId": 700, "type": "file", "file": SimpleUploadedFile("s.mp4", b"abc")})
        r = self.client.delete("/api/shoot-data/?clientId=50", **self.as_("admin"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ClientShootData.objects.count(), 0)

    def test_shooter_sends_raw_data_and_editor_gets_it(self, *_):
        r = self.send("shooter", {"teamId": 900, "type": "file", "videoCount": 5,
                                  "file": SimpleUploadedFile("raw.mp4", b"raw"), "clientName": "Oishii"})
        self.assertEqual(r.status_code, 201, r.content)
        data = r.json()
        self.assertEqual(data["source"], "shooter")
        self.assertEqual(data["shootData"]["videoCount"], 5)
        self.assertEqual(data["planId"], 600)

        # Needs the number of videos, and only their own team
        r = self.send("shooter", {"teamId": 900, "type": "link", "link": "https://x.com/a"})
        self.assertEqual(r.status_code, 400)
        r = self.send("other-shooter", {"teamId": 900, "type": "link", "link": "https://x.com/a", "videoCount": 1})
        self.assertEqual(r.status_code, 404)

        # The shooter sees and downloads it; the client doesn't see it
        self.assertEqual(len(self.client.get("/api/shoot-data/", **self.as_("shooter")).json()), 1)
        self.assertEqual(self.client.get("/api/shoot-data/", **self.as_("client")).json(), [])
        item_id = data["id"]
        self.assertEqual(self.client.get(f"/api/shoot-data/{item_id}/file/?auth=shooter").status_code, 200)
        self.assertEqual(self.client.get(f"/api/shoot-data/{item_id}/file/?auth=client").status_code, 403)

        # The admin sends it to the editor, who sees it and confirms it
        self.client.post(f"/api/shoot-data/{item_id}/assign-editor/", {"editorUserId": 4},
                         content_type="application/json", **self.as_("admin"))
        editor_list = self.client.get("/api/shoot-data/", **self.as_("editor")).json()
        self.assertEqual(editor_list[0]["shootData"]["fileName"], "raw.mp4")
        self.assertEqual(self.client.get(f"/api/shoot-data/{item_id}/file/?auth=editor").status_code, 200)
        r = self.client.post(f"/api/shoot-data/{item_id}/received/", **self.as_("editor"))
        self.assertEqual(r.status_code, 200)

        # Re-send as a link: same item, the file is replaced
        r = self.send("shooter", {"teamId": 900, "type": "link", "link": "https://drive.google.com/r", "videoCount": 6})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ClientShootData.objects.filter(source="shooter").count(), 1)
