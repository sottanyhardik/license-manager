"""P1a: SourceDocument registry — provenance + dedupe by (source, sha256)."""
import hashlib
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from apps.core.models import SourceDocument
from apps.core.services import source_documents as sd

PDF = b"%PDF-1.4\nbody"


class RegisterDocumentTests(TestCase):
    def test_new_document_records_hash_size_and_provenance(self):
        before = timezone.now()
        doc, created = sd.register_document(
            PDF, source=SourceDocument.ICEGATE, kind=SourceDocument.BOE_PDF,
            source_url="https://example.test/be?no=1", filename="be.pdf", metadata={"be": "1"})
        assert created is True
        assert doc.sha256 == hashlib.sha256(PDF).hexdigest()
        assert doc.size == len(PDF)
        assert doc.source_url == "https://example.test/be?no=1" and doc.original_filename == "be.pdf"
        assert doc.fetched_at >= before and doc.metadata == {"be": "1"}

    def test_same_bytes_same_source_is_deduplicated(self):
        first, c1 = sd.register_document(PDF, source=SourceDocument.UPLOAD, kind=SourceDocument.BOE_PDF)
        second, c2 = sd.register_document(PDF, source=SourceDocument.UPLOAD, kind=SourceDocument.LICENCE_PDF)
        assert (c1, c2) == (True, False)
        assert first.pk == second.pk and SourceDocument.objects.count() == 1

    def test_same_bytes_different_source_is_a_separate_record(self):
        sd.register_document(PDF, source=SourceDocument.UPLOAD, kind=SourceDocument.BOE_PDF)
        _, created = sd.register_document(PDF, source=SourceDocument.ICEGATE, kind=SourceDocument.BOE_PDF)
        assert created is True and SourceDocument.objects.count() == 2

    def test_empty_content_is_rejected(self):
        with pytest.raises(ValueError):
            sd.register_document(b"", source=SourceDocument.UPLOAD, kind=SourceDocument.OTHER)

    def test_db_enforces_uniqueness(self):
        sd.register_document(PDF, source=SourceDocument.UPLOAD, kind=SourceDocument.OTHER)
        with pytest.raises(IntegrityError):
            SourceDocument.objects.create(source=SourceDocument.UPLOAD, kind=SourceDocument.OTHER, sha256=hashlib.sha256(PDF).hexdigest(), size=1)

    def test_is_known(self):
        assert sd.is_known(PDF, SourceDocument.UPLOAD) is False
        sd.register_document(PDF, source=SourceDocument.UPLOAD, kind=SourceDocument.OTHER)
        assert sd.is_known(PDF, SourceDocument.UPLOAD) is True


class RecordUploadTests(TestCase):
    def test_registers_upload_and_rewinds_the_file(self):
        up = SimpleUploadedFile("lic.pdf", PDF, content_type="application/pdf")
        doc = sd.record_upload(up, kind=SourceDocument.LICENCE_PDF)
        assert doc is not None and doc.original_filename == "lic.pdf" and doc.source == SourceDocument.UPLOAD
        assert up.read() == PDF  # parser still sees the whole file

    def test_failure_is_logged_not_raised(self):
        up = SimpleUploadedFile("lic.pdf", PDF)
        with mock.patch.object(sd, "register_document", side_effect=RuntimeError("db down")):
            assert sd.record_upload(up, kind=SourceDocument.LICENCE_PDF) is None
        assert up.read() == PDF


@pytest.mark.django_db
class TestUploadEndpointsRegisterDocuments:
    URL = "/api/licenses/parse-pdf/"
    PARSER = "apps.license.api.views.parse_pdf.parse_dfia_pdf"

    def _client(self):
        import io

        from django.contrib.auth.models import Group
        from pypdf import PdfWriter
        from rest_framework.test import APIClient

        from apps.accounts.models import User

        w = PdfWriter()
        w.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        w.write(buf)
        self.pdf = buf.getvalue()
        user = User.objects.create_user(username="sd_up", email="sd@example.com", password="x")
        user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
        c = APIClient()
        c.force_authenticate(user)
        return c

    def _post(self, c, data):
        return c.post(self.URL, {"file": SimpleUploadedFile("l.pdf", data, content_type="application/pdf")}, format="multipart")

    def test_valid_upload_is_registered_once(self):
        c = self._client()
        with mock.patch(self.PARSER, return_value={"license_number": "123"}):
            self._post(c, self.pdf)
            self._post(c, self.pdf)
        docs = SourceDocument.objects.filter(kind=SourceDocument.LICENCE_PDF)
        assert docs.count() == 1 and docs.first().sha256 == hashlib.sha256(self.pdf).hexdigest()

    def test_rejected_upload_is_not_registered(self):
        c = self._client()
        r = self._post(c, b"<html><script>alert(1)</script></html>")
        assert r.status_code == 400 and SourceDocument.objects.count() == 0
