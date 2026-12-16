"""
Tests for the whole work flow, from registering a client to the approved video.

Run them with:   python manage.py test
(Django makes a separate, empty test database, so your real data is not touched.)
"""

import json
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from uploads.models import UploadedFile

TEST_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class WorkFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    # ----- small helpers -----

    def get(self, url):
        return self.client.get(url)

    def post(self, url, data=None):
        return self.client.post(url, json.dumps(data or {}), content_type="application/json")

    def patch(self, url, data):
        return self.client.patch(url, json.dumps(data), content_type="application/json")

    def tomorrow(self):
        return (timezone.localdate() + timedelta(days=1)).isoformat()

    def make_client(self, name="ABC Cafe"):
        response = self.post("/api/clients/", {"businessName": name, "phone": "9876543210"})
        self.assertEqual(response.status_code, 201)
        return response.json()

    def make_approved_plan(self, client):
        plan = self.post("/api/plans/", {"clientId": client["id"], "link": "https://docs.example.com/plan"}).json()
        plan = self.post(f"/api/plans/{plan['id']}/send-for-review/").json()
        self.post(f"/api/plans/review/{plan['reviewToken']}/", {"decision": "Approved"})
        return plan

    def upload(self, name="raw.mp4", content=b"video-bytes"):
        response = self.client.post("/api/files/", {"file": SimpleUploadedFile(name, content)})
        self.assertEqual(response.status_code, 201)
        return response.json()

    # ----- the full flow -----

    def test_full_work_flow(self):
        # Step 1: register a client
        client = self.make_client()
        self.assertEqual(client["status"], "Registered")

        # Step 2-3: plan, sent for review, client asks for changes, then approves
        plan = self.post("/api/plans/", {"clientId": client["id"], "link": "https://example.com/p"}).json()
        self.assertEqual(plan["status"], "Draft")
        plan = self.post(f"/api/plans/{plan['id']}/send-for-review/").json()
        token = plan["reviewToken"]
        self.assertTrue(len(token) > 10)

        # "Changes" without text is refused
        self.assertEqual(self.post(f"/api/plans/review/{token}/", {"decision": "Changes Requested"}).status_code, 400)
        self.post(f"/api/plans/review/{token}/", {"decision": "Changes Requested", "comment": "Add a reel"})
        # Answering twice is refused
        self.assertEqual(self.post(f"/api/plans/review/{token}/", {"decision": "Approved"}).status_code, 409)
        self.patch(f"/api/plans/{plan['id']}/", {"link": "https://example.com/p2"})
        plan = self.post(f"/api/plans/{plan['id']}/send-for-review/").json()
        self.assertEqual(plan["reviewToken"], token)  # same link as before
        plan = self.post(f"/api/plans/review/{token}/", {"decision": "Approved"}).json()
        self.assertEqual(plan["status"], "Approved")
        self.assertEqual([h["action"] for h in plan["reviewHistory"]],
                         ["Sent for Review", "Changes Requested", "Sent for Review", "Approved"])
        # An approved plan is locked
        self.assertEqual(self.patch(f"/api/plans/{plan['id']}/", {"link": "https://x.com"}).status_code, 409)

        # Step 4: booking
        booking = self.post("/api/bookings/", {"planId": plan["id"]}).json()
        same = self.post("/api/bookings/", {"planId": plan["id"]}).json()
        self.assertEqual(booking["id"], same["id"])
        booked = self.post(f"/api/bookings/book/{booking['token']}/", {"date": self.tomorrow(), "slotId": "slot1"})
        self.assertEqual(booked.status_code, 200)
        self.assertEqual(booked.json()["status"], "Booked")

        # Step 5: team, shoot completed, raw data (file)
        team = self.post("/api/teams/", {"planId": plan["id"], "members": [{"name": "Ravi", "phone": "9000000001"}]}).json()
        self.assertEqual(team["members"], [{"name": "Ravi", "phone": "9000000001"}])
        # Raw data before "Shooting Completed" is refused
        self.assertEqual(self.post(f"/api/teams/shoot/{team['token']}/raw-data/", {"type": "link", "link": "https://d.com/x"}).status_code, 409)
        self.post(f"/api/teams/shoot/{team['token']}/completed/")
        raw = self.upload()
        team = self.post(f"/api/teams/shoot/{team['token']}/raw-data/", {"type": "file", "fileId": raw["fileId"]}).json()
        self.assertEqual(team["status"], "Raw Data Received")
        self.assertEqual(team["rawData"]["fileName"], "raw.mp4")

        # The raw file can be downloaded with its original name
        download = self.get(f"/api/files/{raw['fileId']}/download/")
        self.assertEqual(download.status_code, 200)
        self.assertIn("raw.mp4", download["Content-Disposition"])
        self.assertEqual(b"".join(download.streaming_content), b"video-bytes")

        # Step 7: editor + job
        editor = self.post("/api/editors/", {"name": "Meena", "phone": "9111111111"}).json()
        job = self.post("/api/jobs/", {"teamId": team["id"], "editorId": editor["id"]}).json()
        self.assertEqual(job["status"], "Sent to Editor")
        self.assertEqual(job["clientId"], client["id"])

        # Step 8: work completed, edited video (link), sent to client
        self.post(f"/api/jobs/edit/{job['token']}/completed/")
        self.post(f"/api/jobs/edit/{job['token']}/edited-video/", {"type": "link", "link": "https://drive.example.com/v1"})
        job = self.post(f"/api/jobs/{job['id']}/send-to-client/").json()
        client_token = job["clientToken"]

        # Step 9: client rejects → re-edit with a FILE → client approves
        job = self.post(f"/api/jobs/video/{client_token}/", {"decision": "Video Rejected"}).json()
        self.assertEqual(job["status"], "Video Rejected")
        job = self.post("/api/jobs/", {"teamId": team["id"], "editorId": editor["id"]}).json()
        self.assertEqual(job["status"], "Sent to Editor")
        self.post(f"/api/jobs/edit/{job['token']}/completed/")
        edited = self.upload("final.mp4", b"final")
        self.post(f"/api/jobs/edit/{job['token']}/edited-video/", {"type": "file", "fileId": edited["fileId"]})
        job = self.post(f"/api/jobs/{job['id']}/send-to-client/").json()
        self.assertEqual(job["clientToken"], client_token)  # same client link
        job = self.post(f"/api/jobs/video/{client_token}/", {"decision": "Video Approved"}).json()
        self.assertEqual(job["status"], "Video Approved")
        self.assertEqual(len(job["videoReviews"]), 2)

        # An approved video can't be sent for editing again
        self.assertEqual(self.post("/api/jobs/", {"teamId": team["id"], "editorId": editor["id"]}).status_code, 409)

        # The editor has a job, so can't be deleted
        self.assertEqual(self.client.delete(f"/api/editors/{editor['id']}/").status_code, 409)

        # Deleting the client deletes everything of theirs, including the files on disk
        stored = [UploadedFile.objects.get(id=raw["fileId"]).file, UploadedFile.objects.get(id=edited["fileId"]).file]
        paths = [f.path for f in stored]
        self.assertEqual(self.client.delete(f"/api/clients/{client['id']}/").status_code, 200)
        self.assertEqual(self.get("/api/plans/").json(), [])
        self.assertEqual(self.get("/api/bookings/").json(), [])
        self.assertEqual(self.get("/api/teams/").json(), [])
        self.assertEqual(self.get("/api/jobs/").json(), [])
        self.assertEqual(UploadedFile.objects.count(), 0)
        import os
        self.assertFalse(any(os.path.exists(p) for p in paths))

        # Now the editor has no jobs and can be deleted
        self.assertEqual(self.client.delete(f"/api/editors/{editor['id']}/").status_code, 200)

    # ----- the safety rules -----

    def test_business_name_is_unique_ignoring_capitals(self):
        self.make_client("ABC Cafe")
        response = self.post("/api/clients/", {"businessName": "  abc cafe "})
        self.assertEqual(response.status_code, 409)

    def test_patch_changes_only_given_fields(self):
        client = self.make_client()
        updated = self.patch(f"/api/clients/{client['id']}/", {"status": "Planning"}).json()
        self.assertEqual(updated["status"], "Planning")
        self.assertEqual(updated["phone"], "9876543210")

    def test_slot_cannot_be_booked_twice(self):
        first = self.make_approved_plan(self.make_client("First"))
        second = self.make_approved_plan(self.make_client("Second"))
        b1 = self.post("/api/bookings/", {"planId": first["id"]}).json()
        b2 = self.post("/api/bookings/", {"planId": second["id"]}).json()

        when = {"date": self.tomorrow(), "slotId": "slot2"}
        self.assertEqual(self.post(f"/api/bookings/book/{b1['token']}/", when).status_code, 200)
        self.assertEqual(self.post(f"/api/bookings/book/{b2['token']}/", when).status_code, 409)

        # After cancelling, the slot is free again
        self.post(f"/api/bookings/{b1['id']}/cancel/")
        self.assertEqual(self.post(f"/api/bookings/book/{b2['token']}/", when).status_code, 200)

    def test_past_date_cannot_be_booked(self):
        plan = self.make_approved_plan(self.make_client())
        booking = self.post("/api/bookings/", {"planId": plan["id"]}).json()
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        response = self.post(f"/api/bookings/book/{booking['token']}/", {"date": yesterday, "slotId": "slot1"})
        self.assertEqual(response.status_code, 400)

    def test_unapproved_plan_cannot_be_scheduled(self):
        client = self.make_client()
        plan = self.post("/api/plans/", {"clientId": client["id"], "link": "https://example.com"}).json()
        self.assertEqual(self.post("/api/bookings/", {"planId": plan["id"]}).status_code, 409)

    def test_editor_phone_is_unique(self):
        self.post("/api/editors/", {"name": "A", "phone": "9000000000"})
        self.assertEqual(self.post("/api/editors/", {"name": "B", "phone": "9000000000"}).status_code, 409)

    def test_wrong_link_gives_404(self):
        self.assertEqual(self.get("/api/plans/review/not-a-real-token/").status_code, 404)
        self.assertEqual(self.get("/api/bookings/book/nope/").status_code, 404)
        self.assertEqual(self.get("/api/teams/shoot/nope/").status_code, 404)
        self.assertEqual(self.get("/api/jobs/edit/nope/").status_code, 404)
        self.assertEqual(self.get("/api/jobs/video/nope/").status_code, 404)

    def test_notifications(self):
        self.post("/api/notifications/", {"message": "First", "link": "/plans"})
        self.post("/api/notifications/", {"message": "Second"})
        items = self.get("/api/notifications/").json()
        self.assertEqual([n["message"] for n in items], ["Second", "First"])  # newest first
        self.post("/api/notifications/read-all/")
        self.assertTrue(all(n["read"] for n in self.get("/api/notifications/").json()))
