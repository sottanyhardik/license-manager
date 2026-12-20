"""created_by / modified_by must be filled from the authenticated API user."""
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.core.models import PortModel, get_current_user

pytestmark = pytest.mark.django_db


def _client(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


def test_api_create_and_update_record_the_acting_user():
    creator = User.objects.create_superuser(username="aud-creator", password="x-Strong-pass-91")
    editor = User.objects.create_superuser(username="aud-editor", password="x-Strong-pass-91")

    created = _client(creator).post("/api/masters/ports/", {"code": "INAAA", "name": "Port A"}, format="json")
    assert created.status_code == 201, created.content
    port = PortModel.objects.get(code="INAAA")
    assert port.created_by_id == creator.pk and port.modified_by_id == creator.pk

    updated = _client(editor).patch(f"/api/masters/ports/{port.pk}/", {"name": "Port A2"}, format="json")
    assert updated.status_code == 200, updated.content
    port.refresh_from_db()
    assert port.created_by_id == creator.pk and port.modified_by_id == editor.pk


def test_current_user_does_not_leak_between_requests():
    user = User.objects.create_superuser(username="aud-leak", password="x-Strong-pass-91")
    _client(user).get("/api/auth/me/")

    assert get_current_user() is None
