"""The licence PDF parse endpoint rejects oversize / non-PDF / oversize-page uploads before parsing."""
import io
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfWriter
from rest_framework.test import APIClient

URL = "/api/licenses/parse-pdf/"
PARSER = "apps.license.api.views.parse_pdf.parse_dfia_pdf"


def _pdf(pages=1):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _client():
    from apps.accounts.models import User

    user = User.objects.create_user(username="lic_up", email="a@example.com", password="x")
    user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
    c = APIClient()
    c.force_authenticate(user)
    return c


def _post(c, data, name="l.pdf"):
    return c.post(URL, {"file": SimpleUploadedFile(name, data, content_type="application/pdf")}, format="multipart")


@pytest.mark.django_db
class TestLicensePdfUploadLimits:
    def test_oversize_rejected_before_parse(self, settings):
        settings.BOE_PDF_MAX_UPLOAD_MB = 1
        with mock.patch(PARSER) as parser:
            r = _post(_client(), _pdf() + b"%" + b"x" * (1024 * 1024))
        assert r.status_code == 400 and "limit" in r.data["detail"]
        parser.assert_not_called()

    def test_non_pdf_rejected_before_parse(self):
        with mock.patch(PARSER) as parser:
            r = _post(_client(), b"<html><script>alert(1)</script></html>")
        assert r.status_code == 400
        parser.assert_not_called()

    def test_page_cap(self, settings):
        settings.BOE_PDF_MAX_PAGES = 2
        with mock.patch(PARSER) as parser:
            r = _post(_client(), _pdf(pages=3))
        assert r.status_code == 400
        parser.assert_not_called()

    def test_valid_pdf_reaches_parser(self):
        with mock.patch(PARSER, return_value={}) as parser:
            r = _post(_client(), _pdf())
        assert r.status_code == 422  # no licence number in the mocked result
        parser.assert_called_once()
