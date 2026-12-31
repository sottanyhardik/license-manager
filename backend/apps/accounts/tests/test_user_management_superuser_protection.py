"""DEF-006: a USER_MANAGER must not be able to act on superuser/staff accounts."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()
PW = "Strong-Pass-12345!"
BASE = "/api/auth/users/"


def _client(user):
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return c


@pytest.fixture
def manager(db):
    u = User.objects.create_user(username="um", password=PW)
    u.groups.add(Group.objects.get_or_create(name="USER_MANAGER")[0])
    return u


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(username="boss", password=PW, email="boss@example.com")


@pytest.fixture
def staff(db):
    return User.objects.create_user(username="staffer", password=PW, is_staff=True)


@pytest.fixture
def ordinary(db):
    return User.objects.create_user(username="ordinary", password=PW)


@pytest.mark.django_db
@pytest.mark.parametrize("target", ["superuser", "staff"])
class TestProtectedAccounts:
    def test_manager_cannot_reset_password(self, manager, target, request):
        victim = request.getfixturevalue(target)
        r = _client(manager).post(f"{BASE}{victim.id}/reset-password/", {"password": "New-Pass-98765!"}, format="json")
        assert r.status_code == 404
        assert User.objects.get(pk=victim.pk).check_password(PW)

    def test_manager_cannot_patch_or_delete(self, manager, target, request):
        victim = request.getfixturevalue(target)
        c = _client(manager)
        assert c.patch(f"{BASE}{victim.id}/", {"email": "evil@example.com", "is_active": False, "roles": ["USER_MANAGER"]}, format="json").status_code == 404
        assert c.get(f"{BASE}{victim.id}/").status_code == 404
        assert c.delete(f"{BASE}{victim.id}/").status_code == 404
        v = User.objects.get(pk=victim.pk)
        assert v.is_active and v.email != "evil@example.com" and v.get_role_codes() == []

    def test_manager_does_not_see_them_in_the_list(self, manager, target, request):
        victim = request.getfixturevalue(target)
        data = _client(manager).get(BASE).data
        usernames = [u["username"] for u in (data["results"] if isinstance(data, dict) else data)]
        assert victim.username not in usernames
        assert "um" in usernames

    def test_superuser_can_still_manage_them(self, superuser, target, request):
        if target == "superuser":
            victim = User.objects.create_superuser(username="boss2", password=PW)
        else:
            victim = request.getfixturevalue(target)
        c = _client(superuser)
        assert c.get(f"{BASE}{victim.id}/").status_code == 200
        r = c.post(f"{BASE}{victim.id}/reset-password/", {"password": "New-Pass-98765!"}, format="json")
        assert r.status_code == 200 and User.objects.get(pk=victim.pk).check_password("New-Pass-98765!")


@pytest.mark.django_db
def test_manager_still_manages_ordinary_users(manager, ordinary):
    c = _client(manager)
    assert c.get(f"{BASE}{ordinary.id}/").status_code == 200
    assert c.patch(f"{BASE}{ordinary.id}/", {"first_name": "Ann"}, format="json").status_code == 200
    assert c.post(f"{BASE}{ordinary.id}/reset-password/", {"password": "New-Pass-98765!"}, format="json").status_code == 200
    assert User.objects.get(pk=ordinary.pk).check_password("New-Pass-98765!")


@pytest.mark.django_db
def test_manager_cannot_grant_superuser_flags(manager, ordinary):
    c = _client(manager)
    c.patch(f"{BASE}{ordinary.id}/", {"is_superuser": True, "is_staff": True}, format="json")
    u = User.objects.get(pk=ordinary.pk)
    assert not u.is_superuser and not u.is_staff
    r = c.post(BASE, {"username": "fresh", "is_superuser": True, "password": PW}, format="json")
    assert not User.objects.filter(username="fresh", is_superuser=True).exists()
