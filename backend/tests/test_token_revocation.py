import pytest
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import RevokedAccessToken

LOGOUT = "/api/auth/logout/"
RESET = "/api/auth/password-reset-confirm/"


@pytest.mark.django_db
def test_logout_revokes_access_token_immediately(test_user):
    refresh = RefreshToken.for_user(test_user)
    at = refresh.access_token
    access = str(at)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    assert c.post(LOGOUT, {"refresh": str(refresh)}, format="json").status_code == 205
    assert RevokedAccessToken.objects.filter(jti=at["jti"]).exists()
    assert c.get("/api/auth/me/").status_code == 401


@pytest.mark.django_db
def test_password_reset_blacklists_outstanding_refresh_tokens(test_user):
    refresh = RefreshToken.for_user(test_user)
    uid = urlsafe_base64_encode(force_bytes(test_user.pk))
    token = default_token_generator.make_token(test_user)

    r = APIClient().post(RESET, {"uid": uid, "token": token, "new_password": "Zx9!reset-Pass-4471"}, format="json")
    assert r.status_code == 200

    r = APIClient().post("/api/auth/refresh/", {"refresh": str(refresh)}, format="json")
    assert r.status_code == 401
