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
    # is_superuser/is_staff are read-only for non-superusers: the request succeeds, the flags are ignored.
    r = c.patch(f"{BASE}{ordinary.id}/", {"is_superuser": True, "is_staff": True}, format="json")
    assert r.status_code == 200
    u = User.objects.get(pk=ordinary.pk)
    assert not u.is_superuser and not u.is_staff
    assert r.data["is_superuser"] is False and r.data["is_staff"] is False


@pytest.mark.django_db
def test_manager_cannot_create_a_privileged_user(manager):
    r = _client(manager).post(
        BASE, {"username": "fresh", "is_superuser": True, "is_staff": True, "password": PW}, format="json")
    assert r.status_code == 201, r.data
    created = User.objects.filter(username="fresh").first()
    assert created is None or (not created.is_superuser and not created.is_staff)


@pytest.fixture
def staff_manager(db):
    """A USER_MANAGER who is also is_staff (not superuser): the case the own-row clause exists for."""
    u = User.objects.create_user(username="staffmgr", password=PW, is_staff=True)
    u.groups.add(Group.objects.get_or_create(name="USER_MANAGER")[0])
    return u


@pytest.mark.django_db
class TestStaffManagerOwnRow:
    def test_sees_and_edits_own_row_but_not_other_privileged_accounts(self, staff_manager, superuser, staff, ordinary):
        c = _client(staff_manager)
        data = c.get(BASE).data
        usernames = {u["username"] for u in (data["results"] if isinstance(data, dict) else data)}
        assert usernames == {"staffmgr", "ordinary"}
        assert c.get(f"{BASE}{staff_manager.id}/").status_code == 200
        assert c.patch(f"{BASE}{staff_manager.id}/", {"first_name": "Sam"}, format="json").status_code == 200
        assert User.objects.get(pk=staff_manager.pk).first_name == "Sam"
        assert c.get(f"{BASE}{staff.id}/").status_code == 404
        assert c.get(f"{BASE}{superuser.id}/").status_code == 404

    def test_cannot_change_own_privilege_flags(self, staff_manager):
        c = _client(staff_manager)
        r = c.patch(f"{BASE}{staff_manager.id}/", {"is_superuser": True, "is_staff": False}, format="json")
        assert r.status_code == 200
        u = User.objects.get(pk=staff_manager.pk)
        assert u.is_staff and not u.is_superuser


@pytest.mark.django_db
@pytest.mark.parametrize("target", ["superuser", "staff"])
class TestFiltersCannotRevealProtectedAccounts:
    def _usernames(self, client, query):
        data = client.get(f"{BASE}?{query}").data
        return {u["username"] for u in (data["results"] if isinstance(data, dict) else data)}

    def test_search_role_and_status_filters(self, manager, target, request):
        victim = request.getfixturevalue(target)
        victim.groups.add(Group.objects.get_or_create(name="USER_MANAGER")[0])
        c = _client(manager)
        assert victim.username not in self._usernames(c, f"search={victim.username}")
        assert victim.username not in self._usernames(c, "search=" + (victim.email or victim.username))
        assert victim.username not in self._usernames(c, "role=USER_MANAGER")
        assert victim.username not in self._usernames(c, "is_active=true")
        assert "um" in self._usernames(c, "role=USER_MANAGER")


@pytest.mark.django_db
class TestPut:
    @pytest.mark.parametrize("target", ["superuser", "staff"])
    def test_put_on_protected_account_is_404_and_changes_nothing(self, manager, target, request):
        victim = request.getfixturevalue(target)
        r = _client(manager).put(
            f"{BASE}{victim.id}/", {"username": victim.username, "email": "evil@example.com", "is_active": False}, format="json")
        assert r.status_code == 404
        v = User.objects.get(pk=victim.pk)
        assert v.is_active and v.email != "evil@example.com"

    def test_put_on_ordinary_user_still_works(self, manager, ordinary):
        r = _client(manager).put(
            f"{BASE}{ordinary.id}/", {"username": "ordinary", "email": "o@example.com", "first_name": "Olive"}, format="json")
        assert r.status_code == 200, r.data
        assert User.objects.get(pk=ordinary.pk).first_name == "Olive"
