import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.license.models import LicenseDetailsModel, LicenseDocumentModel


@pytest.mark.django_db
def test_document_upload_over_limit_rejected_and_small_accepted(settings):
    from apps.accounts.models import User

    settings.BOE_PDF_MAX_UPLOAD_MB = 1
    user = User.objects.create_user(username="doc_up", email="d@example.com", password="x", is_superuser=True, is_staff=True)
    lic = LicenseDetailsModel.objects.create(license_number="DOC-LIMIT-1")
    c = APIClient()
    c.force_authenticate(user)
    url = f"/api/licenses/{lic.pk}/documents/"

    big = SimpleUploadedFile("big.pdf", b"x" * (1024 * 1024 + 1))
    r = c.post(url, {"file": big, "type": "OTHER"}, format="multipart")
    assert r.status_code == 400 and "limit" in r.data["error"]
    assert not LicenseDocumentModel.objects.filter(license=lic).exists()

    ok = SimpleUploadedFile("ok.pdf", b"x" * 100)
    assert c.post(url, {"file": ok, "type": "OTHER"}, format="multipart").status_code in (200, 201)
