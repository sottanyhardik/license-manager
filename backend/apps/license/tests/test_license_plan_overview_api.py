"""Read-only plan overview / mapping review / plan views: shape, derived status, no writes."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.models import (ActivityLog, CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemNameModel,
                              SionNormClassModel)
from apps.license.models import (LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel,
                                 LicenseItemPlan, SionPlanningRule)
from apps.license.tests.test_auto_plan_license_api import setup_planning_env  # noqa: F401

pytestmark = pytest.mark.django_db


def _lic(env, number="OV-1", norm="E1"):
    lic = LicenseDetailsModel.objects.create(
        exporter=env["company"], license_number=number, license_date=date.today(),
        license_expiry_date=date.today() + timedelta(days=30))
    LicenseExportItemModel.objects.create(license=lic, norm_class=env["sions"][norm], cif_fc=Decimal("1000"))
    return lic


def _imp(lic, hsn="04022010", with_item=None, serial=1):
    hs = HSCodeModel.objects.get_or_create(hs_code=hsn, defaults={"product_description": "x", "unit": "kg"})[0]
    it = LicenseImportItemsModel.objects.create(license=lic, serial_number=serial, hs_code=hs, description="Milk",
                                                unit="kg", quantity=100, available_quantity=100)
    if with_item:
        it.items.add(*with_item)
    return it


def _names(*n):
    return [ItemNameModel.objects.get_or_create(name=x)[0] for x in n]


def test_overview_shape_and_mapping_status(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    a, b = _names("A-ITEM", "B-ITEM")
    _imp(lic, with_item=[a, b])
    r = env["client"].get(reverse("license:license-plan-overview", args=[lic.pk]))
    assert r.status_code == 200
    s = r.data["sions"][0]
    assert s["norm"] == "E1" and s["export_items"][0]["cif_fc"] == "1000.00"
    assert s["import_items"][0]["mapping"]["status"] == "MULTI_MATCH"
    assert s["engine_vs_saved"] == "NOT_SAVED"
    assert {x["outcome"] for x in s["rules"]} <= {"MATCHED", "SHADOWED", "NO_MATCH"}
    assert r.data["warnings"] == []


def test_mapping_review_statuses(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    one = _imp(lic, with_item=[a])
    one.items.set([a])
    unmapped = _imp(lic, hsn="04021010", serial=2)
    unmapped.items.clear()
    r = env["client"].get(reverse("license:license-mapping-review", args=[lic.pk]))
    assert r.status_code == 200
    st = {row["import_item_id"]: row["status"] for row in r.data["import_items"]}
    assert sorted(st.values()) == ["MAPPED", "UNMAPPED"] and st[unmapped.pk] == "UNMAPPED"
    assert "method" not in r.data["import_items"][0]


def test_not_verified_when_hsn_missing(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    it = _imp(lic, with_item=[a])
    LicenseImportItemsModel.objects.filter(pk=it.pk).update(hs_code=None)
    it.items.set([a])  # signals may auto-link extra names on save
    r = env["client"].get(reverse("license:license-mapping-review", args=[lic.pk]))
    assert r.data["import_items"][0]["status"] == "NOT_VERIFIED"


def test_warnings_and_404(setup_planning_env):
    env = setup_planning_env
    lic = LicenseDetailsModel.objects.create(
        exporter=env["company"], license_number="OV-EMPTY", license_date=date.today(),
        license_expiry_date=date.today() + timedelta(days=30))
    r = env["client"].get(reverse("license:license-plan-overview", args=[lic.pk]))
    assert r.status_code == 200 and "NO_EXPORT_MANIFEST" in r.data["warnings"]
    assert env["client"].get(reverse("license:license-plan-overview", args=[999999])).status_code == 404


def test_plan_views_group_and_filter_and_no_writes(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    it = _imp(lic, with_item=[a])
    LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=a, planned_quantity=Decimal("10"),
                                   unit_price=Decimal("2"), planned_cif_fc=Decimal("20"))
    url = reverse("license:license-item-plan-views")
    c = env["client"]
    before = (LicenseItemPlan.objects.count(), ActivityLog.objects.count())
    r = c.get(url, {"group_by": "licence"})
    assert r.status_code == 200 and r.data["summary"]["planned_quantity"] == "10.000"
    assert r.data["results"][0]["planned_cif_fc"] == "20.00"
    assert c.get(url, {"group_by": "import_item", "hs_code": "0402"}).data["results"][0]["import_item_id"] == it.pk
    assert c.get(url, {"group_by": "rule"}).data["results"][0]["rule_id"] is None
    assert c.get(url, {"group_by": "export_item"}).status_code == 200
    assert c.get(url, {"item_name": "zzz"}).data["summary"]["lines"] == 0
    assert c.get(url, {"group_by": "bad"}).status_code == 400
    assert c.get(url, {"stage": "APPROVED"}).status_code == 400
    assert c.get(reverse("license:license-plan-overview", args=[lic.pk])).status_code == 200
    assert (LicenseItemPlan.objects.count(), ActivityLog.objects.count()) == before


def test_anonymous_rejected():
    assert APIClient().get(reverse("license:license-item-plan-views")).status_code in (401, 403)


def test_engine_equals_plan_sion_dry_run_and_is_3dp(setup_planning_env):
    from apps.license.services.sion_planning_execution import PLAN_MODE_ALL, SionPlanningExecutionService
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    _imp(lic, hsn="080211", with_item=[a])
    SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).update(import_item=a)  # resolved output => real lines
    before = (LicenseItemPlan.objects.count(), ActivityLog.objects.count())
    direct = next(r for r in SionPlanningExecutionService.plan_sion(
        env["sions"]["E1"], [lic.pk], persist=False, mode=PLAN_MODE_ALL)["results"] if r["license_id"] == lic.pk)
    s = env["client"].get(reverse("license:license-plan-overview", args=[lic.pk])).data["sions"][0]
    got = sorted((ln["quantity"], ln["rule_id"]) for it in s["import_items"] for ln in it["engine_plan"])
    want = sorted((str(Decimal(str(ln["requested_quantity"])).quantize(Decimal("0.001"))), ln.get("planning_rule_id"))
                  for ln in direct["lines"])
    assert got and got == want and s["engine_error"] is None
    assert all(len(q.split(".")[1]) == 3 for q, _ in got)
    assert (LicenseItemPlan.objects.count(), ActivityLog.objects.count()) == before


def test_engine_vs_saved_same_and_different(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    it = _imp(lic, hsn="080211", with_item=[a])
    SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).update(import_item=a)
    url = reverse("license:license-plan-overview", args=[lic.pk])
    eng = env["client"].get(url).data["sions"][0]["import_items"][0]["engine_plan"]
    assert eng
    e = eng[0]
    LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=a, planned_quantity=Decimal(e["quantity"]),
                                   unit_price=Decimal(e["cif"]) / Decimal(e["quantity"]), planned_cif_fc=Decimal(e["cif"]))
    assert env["client"].get(url).data["sions"][0]["engine_vs_saved"] == "SAME"
    LicenseItemPlan.objects.update(planned_quantity=Decimal("0.001"))
    assert env["client"].get(url).data["sions"][0]["engine_vs_saved"] == "DIFFERENT"


def test_multi_sion_and_role_required(setup_planning_env):
    from django.contrib.auth import get_user_model
    env = setup_planning_env
    lic = _lic(env)
    LicenseExportItemModel.objects.create(license=lic, norm_class=env["sions"]["E5"], cif_fc=Decimal("5"))
    url = reverse("license:license-plan-overview", args=[lic.pk])
    r = env["client"].get(url)
    assert "MULTI_SION" in r.data["warnings"] and {s["norm"] for s in r.data["sions"]} == {"E1", "E5"}
    c = APIClient()
    c.force_authenticate(get_user_model().objects.create_user(username="no-role"))
    assert c.get(url).status_code == 403


def test_multi_sion_saved_plans_are_attributed_to_their_own_sion(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    LicenseExportItemModel.objects.create(license=lic, norm_class=env["sions"]["E5"], cif_fc=Decimal("5"))
    (a,) = _names("A-ITEM")
    it = _imp(lic, hsn="080211", with_item=[a])
    rule = SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).first()
    LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=a, planned_quantity=Decimal("1"),
                                   unit_price=Decimal("1"), planned_cif_fc=Decimal("1"), planning_rule=rule)
    sions = {s["norm"]: s for s in env["client"].get(reverse("license:license-plan-overview", args=[lic.pk])).data["sions"]}
    assert sions["E1"]["import_items"][0]["saved_plan"]
    assert sions["E5"]["import_items"][0]["saved_plan"] == []
    assert sions["E5"]["engine_vs_saved"] == "NOT_SAVED"


def test_dataset_engine_only_lines_are_not_saved_rows_and_eligible_counts_once(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    _imp(lic, hsn="080211", with_item=[a])
    SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).update(import_item=a)
    ov = env["client"].get(reverse("license:license-plan-overview", args=[lic.pk])).data
    eng = sum(Decimal(ln["quantity"]) for s in ov["sions"] for it in s["import_items"] for ln in it["engine_plan"])
    ds = env["client"].get(reverse("license:license-import-item-dataset", args=[lic.pk])).data
    assert ds["count"] > 0 and {r["plan_status"] for r in ds["rows"]} == {"NOT_SAVED"}
    assert Decimal(ds["totals"]["eligible_quantity"]) == eng and ds["totals"]["planned_quantity"] == "0.000"
    assert all(r["plan_id"] is None and r["rule_id"] for r in ds["rows"])
