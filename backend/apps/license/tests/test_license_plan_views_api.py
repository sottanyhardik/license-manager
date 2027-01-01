"""Plan views API: Decimal 3dp/2dp, group_by + filters, permissions, stage, no writes."""
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.models import ActivityLog
from apps.license.models import LicenseItemPlan, SionPlanningRule
from apps.license.tests.test_auto_plan_license_api import setup_planning_env  # noqa: F401
from apps.license.tests.test_license_plan_overview_api import _imp, _lic, _names

pytestmark = pytest.mark.django_db
URL = "license:license-item-plan-views"


def _plan(lic, it, name, qty, cif, rule=None, **kw):
    return LicenseItemPlan.objects.create(
        import_item=it, license=lic, item_name=name, planned_quantity=Decimal(qty), unit_price=Decimal("1"),
        planned_cif_fc=Decimal(cif), planning_rule=rule, **kw)


def test_decimal_sums_3dp_and_2dp(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    it = _imp(lic, with_item=[a])
    _plan(lic, it, a, "0.1", "0.10")
    _plan(lic, it, a, "0.2", "0.20")
    r = env["client"].get(reverse(URL), {"group_by": "licence"})
    assert r.data["summary"]["planned_quantity"] == "0.300"  # float math would give 0.30000000000000004
    assert r.data["results"][0]["planned_cif_fc"] == "0.30" and r.data["results"][0]["lines"] == 2


def test_group_by_rule_and_filters(setup_planning_env):
    env = setup_planning_env
    c = env["client"]
    rule = SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).first()
    lic1, lic2 = _lic(env, "V-1"), _lic(env, "V-2", norm="E5")
    a, b = _names("A-ITEM", "B-ITEM")
    i1, i2 = _imp(lic1, with_item=[a]), _imp(lic2, hsn="09011100", with_item=[b])
    _plan(lic1, i1, a, "5", "5", rule=rule)
    _plan(lic2, i2, b, "7", "7")
    r = c.get(reverse(URL), {"group_by": "rule"})
    by = {x["rule_id"]: x for x in r.data["results"]}
    assert by[rule.pk]["planned_quantity"] == "5.000" and by[None]["planned_quantity"] == "7.000"
    assert c.get(reverse(URL), {"rule_id": rule.pk}).data["summary"]["lines"] == 1
    assert c.get(reverse(URL), {"norm": "e1"}).data["summary"]["planned_quantity"] == "5.000"
    assert c.get(reverse(URL), {"license_number": "V-2"}).data["summary"]["planned_quantity"] == "7.000"
    assert c.get(reverse(URL), {"item_name": "b-it"}).data["summary"]["lines"] == 1
    assert c.get(reverse(URL), {"hs_code": "0901"}).data["summary"]["lines"] == 1
    assert c.get(reverse(URL), {"group_by": "licence"}).data["summary"]["lines"] == 2
    assert c.get(reverse(URL)).data["results"] == []  # no group_by: summary only
    assert c.get(reverse(URL), {"rule_id": 0}).status_code == 400


def test_export_item_group_has_sion_pool(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    rule = SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).first()
    _plan(lic, _imp(lic, with_item=[a]), a, "1", "1", rule=rule)
    row = env["client"].get(reverse(URL), {"group_by": "export_item"}).data["results"][0]
    assert row["sion_cif_pool"] == "1000.00" and row["export_items"][0]["cif_fc"] == "1000.00"


def test_excludes_inactive_and_cancelled_and_writes_nothing(setup_planning_env):
    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    it = _imp(lic, with_item=[a])
    _plan(lic, it, a, "1", "1")
    _plan(lic, it, a, "9", "9", is_cancelled=True, is_active=False)
    _plan(lic, it, a, "8", "8", is_active=False)
    before = (LicenseItemPlan.objects.count(), ActivityLog.objects.count())
    r = env["client"].get(reverse(URL), {"group_by": "licence"})
    assert r.data["summary"]["planned_quantity"] == "1.000" and r.data["stage"] == "PLANNED"
    assert env["client"].post(reverse(URL), {}).status_code == 405
    assert (LicenseItemPlan.objects.count(), ActivityLog.objects.count()) == before


def test_role_required(setup_planning_env):
    from django.contrib.auth import get_user_model
    c = APIClient()
    c.force_authenticate(get_user_model().objects.create_user(username="no-role"))
    assert c.get(reverse(URL)).status_code == 403


def test_export_item_group_query_count_does_not_grow_with_groups(setup_planning_env):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    env = setup_planning_env
    (a,) = _names("A-ITEM")
    rule = SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).first()

    def count():
        with CaptureQueriesContext(connection) as q:
            assert env["client"].get(reverse(URL), {"group_by": "export_item"}).status_code == 200
        return len(q)

    lic = _lic(env, number="Q-1")
    _plan(lic, _imp(lic, with_item=[a]), a, "1", "1", rule=rule)
    one = count()
    for n in (2, 3, 4):
        lic = _lic(env, number=f"Q-{n}")
        _plan(lic, _imp(lic, with_item=[a]), a, "1", "1", rule=rule)
    assert count() == one


def test_allotted_and_remaining_come_from_the_allotment_ledger(setup_planning_env):
    from apps.allotment.models import AllotmentItems, AllotmentModel

    env = setup_planning_env
    lic = _lic(env)
    (a,) = _names("A-ITEM")
    it = _imp(lic, with_item=[a])
    _plan(lic, it, a, "10", "100.00")
    al = AllotmentModel.objects.create(company=lic.exporter, required_quantity=Decimal("100"))
    AllotmentItems.objects.create(allotment=al, item=it, allocation_basis="PLAN", search_mode="PLAN",
                                  planning_target_item=a, qty=Decimal("4.000"), cif_fc=Decimal("40.00"))
    s = env["client"].get(reverse(URL), {"group_by": "licence"}).data["summary"]
    assert (s["allotted_quantity"], s["remaining_quantity"]) == ("4.000", "6.000")
    assert (s["allotted_cif_fc"], s["remaining_cif_fc"]) == ("40.00", "60.00")


def test_untargeted_allotment_is_shared_over_plan_lines_by_planned_cif(setup_planning_env):
    from apps.allotment.models import AllotmentItems, AllotmentModel

    env = setup_planning_env
    lic = _lic(env)
    a, b = _names("A-ITEM", "B-ITEM")
    it = _imp(lic, with_item=[a])
    _plan(lic, it, a, "10", "100.00")
    _plan(lic, it, b, "10", "200.00")
    al = AllotmentModel.objects.create(company=lic.exporter, required_quantity=Decimal("100"))
    AllotmentItems.objects.create(allotment=al, item=it, allocation_basis="ACTUAL", search_mode="ACTUAL",
                                  qty=Decimal("10.000"), cif_fc=Decimal("100.00"))
    rows = env["client"].get(reverse(URL), {"group_by": "import_item"}).data
    s = rows["summary"]
    assert (s["allotted_quantity"], s["allotted_cif_fc"]) == ("10.000", "100.00")  # sums exactly, no drift
    assert (s["remaining_quantity"], s["remaining_cif_fc"]) == ("10.000", "200.00")


def test_allotment_with_a_parent_target_goes_to_that_plan_line_only(setup_planning_env):
    from apps.allotment.models import AllotmentItems, AllotmentModel

    env = setup_planning_env
    lic = _lic(env)
    a, b = _names("A-ITEM", "B-ITEM")
    it = _imp(lic, with_item=[a])
    pa, pb = _plan(lic, it, a, "10", "100.00"), _plan(lic, it, b, "10", "200.00")
    al = AllotmentModel.objects.create(company=lic.exporter, required_quantity=Decimal("100"), planning_target_item=b)
    AllotmentItems.objects.create(allotment=al, item=it, allocation_basis="ACTUAL", search_mode="ACTUAL",
                                  qty=Decimal("3.000"), cif_fc=Decimal("30.00"))
    from apps.license.services.sion.plan_views import status_with_unlinked
    st = status_with_unlinked([pa, pb])
    assert (st[pa.pk]["used_quantity"], st[pb.pk]["used_quantity"]) == (Decimal("0"), Decimal("3.000"))
    al.planning_target_item = _names("C-UNPLANNED")[0]  # D2: target without a plan line -> not attributed
    al.save(update_fields=["planning_target_item"])
    st = status_with_unlinked([pa, pb])
    assert (st[pa.pk]["used_quantity"], st[pb.pk]["used_quantity"]) == (Decimal("0"), Decimal("0"))


def test_import_item_dataset_is_the_same_numbers_as_plan_views_and_has_no_duplicate_rows(setup_planning_env):
    from apps.allotment.models import AllotmentItems, AllotmentModel

    env = setup_planning_env
    lic = _lic(env)
    a, b = _names("A-ITEM", "B-ITEM")
    it = _imp(lic, with_item=[a])
    rule = SionPlanningRule.objects.filter(sion=env["sions"]["E1"]).first()
    _plan(lic, it, a, "10", "100.00", rule=rule)
    _plan(lic, it, b, "10", "200.00", rule=rule)
    al = AllotmentModel.objects.create(company=lic.exporter, required_quantity=Decimal("100"))
    AllotmentItems.objects.create(allotment=al, item=it, allocation_basis="ACTUAL", search_mode="ACTUAL",
                                  qty=Decimal("6.000"), cif_fc=Decimal("60.00"))
    c = env["client"]
    ds = c.get(reverse("license:license-import-item-dataset", args=[lic.pk]))
    assert ds.status_code == 200, ds.data
    views = c.get(reverse(URL), {"license_number": lic.license_number}).data["summary"]
    t = ds.data["totals"]
    assert (t["planned_quantity"], t["allotted_quantity"], t["remaining_quantity"]) == (
        views["planned_quantity"], views["allotted_quantity"], views["remaining_quantity"])
    keys = [(r["import_item_id"], r["target_item"], r["plan_id"]) for r in ds.data["rows"]]
    assert len(keys) == len(set(keys)) == 2 and all(r["plan_id"] for r in ds.data["rows"])
    assert all(r["license_number"] == lic.license_number and r["sion"] for r in ds.data["rows"])
