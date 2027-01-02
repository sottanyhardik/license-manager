"""SION_PLAN_VERSIONING: every saved plan is a run; the previous lines stay as inactive history."""
import pytest
from django.test import override_settings

from apps.license.models import LicenseItemPlan, SionPlanningRun
from apps.license.services.plan_enforcement import save_plan_lines_for_license
from apps.license.tests.test_canonical_planning import add_item, make_license

pytestmark = pytest.mark.django_db


def _save(lic, item, qty):
    return save_plan_lines_for_license(
        lic, [{"import_item": item.pk, "planned_quantity": qty, "unit_price": 1, "planned_cif_fc": qty}], trigger="t",
    )


@override_settings(SION_PLAN_VERSIONING=True)
def test_replan_keeps_superseded_lines_and_one_current_run():
    lic = make_license()
    item = add_item(lic, serial=1, description="A", available=100)
    first = _save(lic, item, 10)[0]
    second = _save(lic, item, 20)[0]

    first.refresh_from_db()
    assert not first.is_active and first.superseded_at and first.run_id != second.run_id
    assert second.is_active and second.run.is_current
    assert list(SionPlanningRun.objects.filter(license=lic, is_current=True)) == [second.run]
    assert SionPlanningRun.objects.filter(license=lic).count() == 2
    assert LicenseItemPlan.objects.filter(license=lic, is_active=True).count() == 1


def test_flag_off_still_replaces_without_history():
    lic = make_license()
    item = add_item(lic, serial=1, description="A", available=100)
    _save(lic, item, 10)
    _save(lic, item, 20)
    assert LicenseItemPlan.objects.filter(license=lic).count() == 1
    assert not SionPlanningRun.objects.filter(license=lic).exists()
