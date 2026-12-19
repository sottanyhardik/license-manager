import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_access_token_stops_working_after_logout():
    user = User.objects.create_user(username="logout_user", email="l@example.com", password="x")
    refresh = RefreshToken.for_user(user)
    access = str(refresh.access_token)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert client.get("/api/auth/me/").status_code == 200

    assert client.post("/api/auth/logout/", {"refresh": str(refresh)}, format="json").status_code == 205

    assert client.get("/api/auth/me/").status_code == 401
