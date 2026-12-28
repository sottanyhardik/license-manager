"""A password change/reset must end the user's other sessions: existing refresh tokens stop working."""
import pytest
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "N3w-Str0ng-Pass-9271!"


def _refresh_ok(token) -> bool:
    return APIClient().post("/api/auth/refresh/", {"refresh": str(token)}, format="json").status_code == 200


def _user(name="pw_user"):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="Old-Passw0rd-1357!")


def test_forgot_password_reset_revokes_all_refresh_tokens():
    user = _user()
    stolen, other = RefreshToken.for_user(user), RefreshToken.for_user(user)
    res = APIClient().post("/api/auth/password-reset-confirm/", {
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
        "new_password": NEW_PASSWORD,
    }, format="json")
    assert res.status_code == 200
    assert not _refresh_ok(stolen) and not _refresh_ok(other)


def test_admin_reset_password_revokes_the_users_refresh_tokens():
    user = _user("target")
    token = RefreshToken.for_user(user)
    admin = User.objects.create_superuser(username="adm", email="adm@example.com", password="Adm-Passw0rd-1357!")
    client = APIClient()
    client.force_authenticate(admin)
    res = client.post(f"/api/auth/users/{user.pk}/reset-password/", {"password": NEW_PASSWORD}, format="json")
    assert res.status_code == 200
    assert not _refresh_ok(token)


def test_change_password_revokes_other_sessions_but_keeps_the_current_one():
    user = _user("changer")
    current, other_device = RefreshToken.for_user(user), RefreshToken.for_user(user)
    client = APIClient()
    client.force_authenticate(user)
    res = client.post("/api/auth/change-password/", {
        "current_password": "Old-Passw0rd-1357!", "new_password": NEW_PASSWORD, "refresh": str(current),
    }, format="json")
    assert res.status_code == 200
    assert not _refresh_ok(other_device)
    assert _refresh_ok(current)


def test_change_password_without_refresh_revokes_every_session():
    user = _user("changer2")
    tokens = [RefreshToken.for_user(user), RefreshToken.for_user(user)]
    client = APIClient()
    client.force_authenticate(user)
    res = client.post("/api/auth/change-password/", {
        "current_password": "Old-Passw0rd-1357!", "new_password": NEW_PASSWORD}, format="json")
    assert res.status_code == 200
    assert not any(_refresh_ok(t) for t in tokens)


def test_a_foreign_refresh_token_is_never_kept():
    victim, attacker = _user("victim"), _user("attacker")
    victim_token = RefreshToken.for_user(victim)
    client = APIClient()
    client.force_authenticate(attacker)
    client.post("/api/auth/change-password/", {
        "current_password": "Old-Passw0rd-1357!", "new_password": NEW_PASSWORD, "refresh": str(victim_token)}, format="json")
    assert _refresh_ok(victim_token)  # another user's session is untouched
    assert User.objects.get(pk=attacker.pk).check_password(NEW_PASSWORD)


def test_other_users_sessions_are_not_revoked():
    user, bystander = _user("u1"), _user("u2")
    bystander_token = RefreshToken.for_user(bystander)
    token = RefreshToken.for_user(user)
    admin = User.objects.create_superuser(username="adm2", email="adm2@example.com", password="Adm-Passw0rd-1357!")
    client = APIClient()
    client.force_authenticate(admin)
    client.post(f"/api/auth/users/{user.pk}/reset-password/", {"password": NEW_PASSWORD}, format="json")
    assert not _refresh_ok(token)
    assert _refresh_ok(bystander_token)
