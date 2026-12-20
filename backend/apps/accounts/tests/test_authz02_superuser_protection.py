"""AUTHZ-02: USER_MANAGER must not modify or reset superuser accounts."""
import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import User

URL = "/api/auth/users/"


def _client(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c


@pytest.fixture
def manager(db):
    u = User.objects.create_user(username="um", password="Mgr-pass-12345!")
    u.groups.add(Group.objects.get_or_create(name="USER_MANAGER")[0])
    return u


@pytest.fixture
def root(db):
    u = User.objects.create_superuser(username="root", email="r@x.com", password="Root-pass-12345!")
    u.groups.add(Group.objects.get_or_create(name="LICENSE_VIEWER")[0])
    return u


@pytest.fixture
def normal(db):
    return User.objects.create_user(username="normal", password="Norm-pass-12345!")


def _assert_unchanged(root, before):
    root.refresh_from_db()
    assert root.password == before["pw"]
    assert root.is_active is True
    assert root.is_superuser is True
    assert sorted(root.groups.values_list("name", flat=True)) == before["groups"]
    assert root.email == before["email"]


def _snap(root):
    return {"pw": root.password, "groups": sorted(root.groups.values_list("name", flat=True)),
            "email": root.email}


@pytest.mark.django_db
class TestManagerCannotTouchSuperuser:
    def test_patch_denied(self, manager, root):
        before = _snap(root)
        r = _client(manager).patch(f"{URL}{root.pk}/", {"is_active": False, "roles": [], "email": "evil@x.com",
                                                        "password": "Evil-pass-12345!"}, format="json")
        assert r.status_code == 403
        assert set(r.json()) == {"detail"}
        _assert_unchanged(root, before)

    def test_put_denied(self, manager, root):
        before = _snap(root)
        r = _client(manager).put(f"{URL}{root.pk}/", {"username": "root", "is_active": False,
                                                      "roles": ["USER_MANAGER"]}, format="json")
        assert r.status_code == 403
        _assert_unchanged(root, before)

    def test_delete_denied(self, manager, root):
        r = _client(manager).delete(f"{URL}{root.pk}/")
        assert r.status_code == 403
        assert User.objects.filter(pk=root.pk).exists()

    def test_reset_password_denied(self, manager, root):
        before = _snap(root)
        r = _client(manager).post(f"{URL}{root.pk}/reset-password/", {"password": "Evil-pass-12345!"},
                                  format="json")
        assert r.status_code == 403
        _assert_unchanged(root, before)

    def test_retrieve_superuser_still_allowed(self, manager, root):
        assert _client(manager).get(f"{URL}{root.pk}/").status_code == 200

    def test_list_still_includes_superuser(self, manager, root):
        r = _client(manager).get(URL)
        assert r.status_code == 200
        body = r.json()
        rows = body["results"] if isinstance(body, dict) else body
        assert "root" in [x["username"] for x in rows]


@pytest.mark.django_db
class TestManagerCannotEscalate:
    def test_create_with_is_superuser_does_not_create_superuser(self, manager):
        r = _client(manager).post(URL, {"username": "n1", "password": "Norm-pass-12345!",
                                        "is_superuser": True, "is_staff": True}, format="json")
        assert r.status_code in (201, 400, 403)
        u = User.objects.filter(username="n1").first()
        assert u is None or (not u.is_superuser and not u.is_staff)

    def test_patch_normal_user_is_superuser_ignored(self, manager, normal):
        r = _client(manager).patch(f"{URL}{normal.pk}/", {"is_superuser": True, "is_staff": True},
                                   format="json")
        assert r.status_code in (200, 400, 403)
        normal.refresh_from_db()
        assert not normal.is_superuser and not normal.is_staff


@pytest.mark.django_db
class TestAllowedPathsUnchanged:
    def test_manager_edits_normal_user(self, manager, normal):
        r = _client(manager).patch(f"{URL}{normal.pk}/", {"first_name": "Zed"}, format="json")
        assert r.status_code == 200
        normal.refresh_from_db()
        assert normal.first_name == "Zed"

    def test_manager_resets_normal_user_password(self, manager, normal):
        r = _client(manager).post(f"{URL}{normal.pk}/reset-password/", {"password": "New-pass-98765!x"},
                                  format="json")
        assert r.status_code == 200
        normal.refresh_from_db()
        assert normal.check_password("New-pass-98765!x")

    def test_manager_deletes_normal_user(self, manager, normal):
        assert _client(manager).delete(f"{URL}{normal.pk}/").status_code == 204

    def test_superuser_edits_superuser(self, root):
        other = User.objects.create_superuser(username="root2", email="r2@x.com", password="Root-pass-12345!")
        r = _client(root).patch(f"{URL}{other.pk}/", {"first_name": "Boss"}, format="json")
        assert r.status_code == 200
        other.refresh_from_db()
        assert other.first_name == "Boss"

    def test_superuser_resets_superuser_password(self, root):
        other = User.objects.create_superuser(username="root3", email="r3@x.com", password="Root-pass-12345!")
        r = _client(root).post(f"{URL}{other.pk}/reset-password/", {"password": "New-pass-98765!x"},
                               format="json")
        assert r.status_code == 200

    def test_superuser_can_grant_superuser(self, root, normal):
        r = _client(root).patch(f"{URL}{normal.pk}/", {"is_superuser": True}, format="json")
        assert r.status_code == 200
        normal.refresh_from_db()
        assert normal.is_superuser
