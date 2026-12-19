import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def _client():
    client = APIClient()
    client.force_authenticate(User.objects.create_superuser(username="rv-admin", password="x-Strong-pass-91"))
    return client


def test_group_outside_role_codes_is_rejected_and_valid_role_still_works():
    Group.objects.get_or_create(name="LICENSE_VIEWER")
    Group.objects.create(name="LEGACY_PRIVILEGED_GROUP")
    target = User.objects.create_user(username="rv-target", password="x-Strong-pass-91")
    client = _client()

    bad = client.patch(f"/api/auth/users/{target.pk}/", {"roles": ["LEGACY_PRIVILEGED_GROUP"]}, format="json")
    assert bad.status_code == 400
    assert not target.groups.filter(name="LEGACY_PRIVILEGED_GROUP").exists()

    ok = client.patch(f"/api/auth/users/{target.pk}/", {"roles": ["LICENSE_VIEWER"]}, format="json")
    assert ok.status_code == 200


def test_already_held_legacy_group_does_not_block_editing_other_roles():
    Group.objects.get_or_create(name="LICENSE_VIEWER")
    legacy = Group.objects.create(name="LEGACY_PRIVILEGED_GROUP")
    target = User.objects.create_user(username="rv-held", password="x-Strong-pass-91")
    target.groups.add(legacy)

    response = _client().patch(
        f"/api/auth/users/{target.pk}/", {"roles": ["LEGACY_PRIVILEGED_GROUP", "LICENSE_VIEWER"]}, format="json",
    )

    assert response.status_code == 200
