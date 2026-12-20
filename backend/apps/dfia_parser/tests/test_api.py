import tempfile
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.dfia_parser import tasks
from apps.dfia_parser.models import ParserDocument, Status

from . import pdfs


class ApiTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        U = get_user_model()
        kw = {"username": "su"} if U.USERNAME_FIELD == "username" else {"email": "su@x.com"}
        self.c = APIClient(); self.c.force_authenticate(U.objects.create_superuser(password="x", **kw))
        pdfs.text_pdf(f"{self.tmp.name}/a.pdf", [pdfs.FACE, pdfs.ITEMS])

    def test_requires_auth(self):
        self.assertEqual(APIClient().get("/api/dfia-parser/documents/").status_code, 401)

    def test_scan_process_list_stats_items_export(self):
        with override_settings(DFIA_PARSER_DIRS=[self.tmp.name]):
            self.assertEqual(self.c.post("/api/dfia-parser/documents/scan/").json()["new"], 1)
        doc = ParserDocument.objects.get()
        with mock.patch.object(tasks.process_document_task, "delay") as delay:
            r = self.c.post("/api/dfia-parser/documents/process/", {"ids": [doc.pk]}, format="json")
        self.assertEqual((r.status_code, r.json()["queued"]), (202, 1)); delay.assert_called_once_with(doc.pk)
        tasks.process_document_task.apply(args=[doc.pk])  # eager run of the real task
        row = self.c.get("/api/dfia-parser/documents/?search=0310833996").json()
        row = (row["results"] if isinstance(row, dict) else row)[0]
        self.assertEqual((row["status"], row["item_count"]), (Status.REVIEW_REQUIRED, 3))
        s = self.c.get("/api/dfia-parser/documents/stats/").json()
        self.assertEqual((s["total"], s["review_required"], s["import_items"]), (1, 1, 3))
        self.assertEqual(len(self.c.get(f"/api/dfia-parser/documents/{doc.pk}/items/").json()), 3)
        self.assertEqual(self.c.get(f"/api/dfia-parser/documents/{doc.pk}/pdf/")["Content-Type"], "application/pdf")
        for what in ("licences", "items"):
            self.assertEqual(self.c.get(f"/api/dfia-parser/documents/export/?what={what}").status_code, 200)

    def test_approve_blocked_on_errors_and_reject(self):
        with override_settings(DFIA_PARSER_DIRS=[self.tmp.name]):
            self.c.post("/api/dfia-parser/documents/scan/")
        doc = ParserDocument.objects.get()
        ParserDocument.objects.filter(pk=doc.pk).update(
            status=Status.REVIEW_REQUIRED, classification="UNKNOWN")
        self.assertEqual(self.c.post(f"/api/dfia-parser/documents/{doc.pk}/approve/").status_code, 409)
        self.c.post(f"/api/dfia-parser/documents/{doc.pk}/reject/", {"reason": "bad"}, format="json")
        self.assertEqual(ParserDocument.objects.get(pk=doc.pk).status, Status.REJECTED)
