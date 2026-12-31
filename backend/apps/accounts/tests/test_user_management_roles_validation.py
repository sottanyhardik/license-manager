"""DEF-011: unknown role codes are rejected (400); missing Group rows are created."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

User = get_user_model()
BASE = "/api/auth/users/"
PW = "Str0ng#Passw0rd!"


@pytest.fixture
def client(db):
    c = APIClient(raise_request_exception=False)
    c.force_authenticate(User.objects.create_superuser(username="boss", password=PW, email="b@example.com"))
    return c


def _new(username="newbie", **extra):
    return {"username": username, "email": f"{username}@example.com", "password": PW, **extra}


def test_unknown_role_rejected_on_create(client):
    r = client.post(BASE, _new(roles=["NOPE"]), format="json")
    assert r.status_code == 400 and "NOPE" in str(r.data["roles"])
    assert not User.objects.filter(username="newbie").exists()


def test_all_bad_codes_listed(client):
    r = client.post(BASE, _new(roles=["BAD_ONE", "BAD_TWO"]), format="json")
    assert r.status_code == 400
    msg = str(r.data["roles"])
    assert "BAD_ONE" in msg and "BAD_TWO" in msg


def test_mixed_valid_and_invalid_grants_nothing(client):
    u = User.objects.create_user(username="mix", password=PW)
    r = client.patch(f"{BASE}{u.id}/", {"roles": ["LICENSE_VIEWER", "BAD"]}, format="json")
    assert r.status_code == 400
    assert u.get_role_codes() == []
    assert not Group.objects.filter(name="LICENSE_VIEWER").exists()


def test_missing_group_created_on_create(client):
    assert not Group.objects.filter(name="BOE_VIEWER").exists()
    r = client.post(BASE, _new(roles=["BOE_VIEWER"]), format="json")
    assert r.status_code == 201
    assert User.objects.get(username="newbie").get_role_codes() == ["BOE_VIEWER"]


def test_valid_grant_on_patch(client):
    u = User.objects.create_user(username="p", password=PW)
    r = client.patch(f"{BASE}{u.id}/", {"roles": ["TRADE_VIEWER", "TRADE_MANAGER"]}, format="json")
    assert r.status_code == 200
    assert sorted(u.get_role_codes()) == ["TRADE_MANAGER", "TRADE_VIEWER"]


def test_no_roles_key_leaves_roles_alone(client):
    u = User.objects.create_user(username="keep", password=PW)
    u.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
    assert client.patch(f"{BASE}{u.id}/", {"first_name": "X"}, format="json").status_code == 200
    assert u.get_role_codes() == ["REPORT_VIEWER"]


def test_empty_list_clears_roles(client):
    u = User.objects.create_user(username="clr", password=PW)
    u.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
    assert client.patch(f"{BASE}{u.id}/", {"roles": []}, format="json").status_code == 200
    assert u.get_role_codes() == []


@pytest.mark.django_db
def test_legacy_non_role_group_does_not_break_the_edit_round_trip():
    """A group outside ROLE_CODES (e.g. from migrate_auth/admin) must not be returned as a role: the edit form sends
    the returned roles back and validate_roles would otherwise reject them with no checkbox to untick."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group
    from rest_framework.test import APIClient

    User = get_user_model()
    admin = User.objects.create_superuser(username="rt-admin", password="Strong-Pass-12345!")
    user = User.objects.create_user(username="rt-user", password="Strong-Pass-12345!")
    user.groups.add(Group.objects.get_or_create(name="LICENSE_VIEWER")[0], Group.objects.get_or_create(name="legacy_group_x")[0])
    client = APIClient()
    client.force_authenticate(admin)

    got = client.get(f"/api/auth/users/{user.id}/").data
    assert got["roles"] == ["LICENSE_VIEWER"]
    r = client.patch(f"/api/auth/users/{user.id}/", {"first_name": "Rt", "roles": got["roles"]}, format="json")
    assert r.status_code == 200, r.data
