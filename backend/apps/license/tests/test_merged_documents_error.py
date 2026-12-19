"""merged-documents must not leak tracebacks or exception text on failure."""
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.license.models import LicenseDetailsModel, LicenseDocumentModel

pytestmark = pytest.mark.django_db


def test_internal_error_returns_generic_message_without_traceback():
    user = User.objects.create_user(username="md_viewer", email="md@example.com", password="x")
    group, _ = Group.objects.get_or_create(name="LICENSE_VIEWER")
    user.groups.add(group)
    licence = LicenseDetailsModel.objects.create(license_number="0510012345")
    LicenseDocumentModel.objects.create(license=licence, type="LICENSE COPY", file="licenses/x.pdf")
    client = APIClient()
    client.force_authenticate(user=user)

    with mock.patch("pypdf.PdfWriter", side_effect=RuntimeError("secret-internal-detail")):
        response = client.get(f"/api/licenses/{licence.pk}/merged-documents/")

    body = response.content.decode()
    assert response.status_code == 500
    assert "secret-internal-detail" not in body
    assert "Traceback" not in body
