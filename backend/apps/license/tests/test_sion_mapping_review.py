"""Mapping review API: counts, statuses, permissions, no writes."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient
import pytest

from apps.core.models import ActivityLog
from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel
from apps.license.tests.test_auto_plan_license_api import setup_planning_env  # noqa: F401
from apps.license.tests.test_license_plan_overview_api import _imp, _lic, _names

pytestmark = pytest.mark.django_db


def test_counts_and_no_writes(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    a, b = _names("A-ITEM", "B-ITEM")
    _imp(lic, with_item=[a]).items.set([a])
    _imp(lic, hsn="04021010", serial=2).items.set([a, b])
    _imp(lic, hsn="04021020", serial=3).items.clear()
    before = (LicenseImportItemsModel.objects.count(), ActivityLog.objects.count(),
              sum(i.items.count() for i in LicenseImportItemsModel.objects.all()))
    r = env["client"].get(reverse("license:license-mapping-review", args=[lic.pk]))
    assert r.status_code == 200
    assert r.data["counts"] == {"MAPPED": 1, "NOT_VERIFIED": 0, "MULTI_MATCH": 1, "UNMAPPED": 1}
    multi = next(x for x in r.data["import_items"] if x["status"] == "MULTI_MATCH")
    assert sorted(i["name"] for i in multi["items"]) == ["A-ITEM", "B-ITEM"] and multi["reason"]
    assert before == (LicenseImportItemsModel.objects.count(), ActivityLog.objects.count(),
                      sum(i.items.count() for i in LicenseImportItemsModel.objects.all()))


def test_not_verified_without_sion_manifest(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    LicenseExportItemModel.objects.filter(license=lic).delete()  # no SION known -> linked but not verified, never blocked
    (a,) = _names("A-ITEM")
    _imp(lic).items.set([a])
    r = env["client"].get(reverse("license:license-mapping-review", args=[lic.pk]))
    assert r.data["import_items"][0]["status"] == "NOT_VERIFIED"
    assert "SION" in r.data["import_items"][0]["reason"]


def test_permissions_and_404(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    url = reverse("license:license-mapping-review", args=[lic.pk])
    assert APIClient().get(url).status_code in (401, 403)
    outsider = APIClient()
    outsider.force_authenticate(get_user_model().objects.create_user(username="no-role"))
    assert outsider.get(url).status_code == 403
    viewer = get_user_model().objects.create_user(username="viewer")
    viewer.groups.add(Group.objects.get_or_create(name="LICENSE_VIEWER")[0])
    c = APIClient()
    c.force_authenticate(viewer)
    assert c.get(url).status_code == 200
    assert c.post(url, {}).status_code == 405
    assert env["client"].get(reverse("license:license-mapping-review", args=[999999])).status_code == 404
