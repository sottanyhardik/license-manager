"""Licence-level planning reconciliation service + read-only endpoint."""
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.license.models import LicenseDetailsModel, LicenseItemPlan
from apps.license.services.license_planning_reconciliation import reconcile_license_planning
from apps.license.tests.test_e132_cheese_rate_switch import _plan, _split_rule


def _planned(scenario_active=True):
    def scenario(sion, pko, cheese):
        old = _split_rule(sion, "VEG OIL v1", 2, "5.50", pko, cheese, active=scenario_active)
        return old, None
    plans, _old, _new, imp = _plan(scenario)
    return imp.license


@pytest.mark.django_db
def test_reconciliation_totals_and_items(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=False):
        lic = _planned()
    data = reconcile_license_planning(lic.pk)
    kpis = data["kpis"]
    plan_total = sum(p.planned_cif_fc for p in LicenseItemPlan.objects.filter(license=lic))
    assert data["license_number"] == lic.license_number
    assert len(data["items"]) == LicenseItemPlan.objects.filter(license=lic).count() == 2
    assert kpis["new_planned_cif"] == plan_total.quantize(Decimal("0.01")) == Decimal("402.00")
    assert kpis["license_total_cif"] == Decimal("1000.00")
    assert kpis["total_actual_used_cif"] == kpis["actual_boe_cif"] + kpis["actual_allotment_cif"]
    assert kpis["total_accounted_cif"] == kpis["total_actual_used_cif"] + kpis["new_planned_cif"]
    assert kpis["final_balance_cif"] - kpis["overdrawn_cif"] == (
        kpis["license_total_cif"] - kpis["total_accounted_cif"]
    )
    assert data["exceptions"] == []
    cheese = next(i for i in data["items"] if i["item_name"].startswith("CHEESE"))
    assert cheese["unit_price"] == Decimal("5.50")
    assert cheese["planned_cif_fc"] == Decimal("330.00")


@pytest.mark.django_db
def test_reconciliation_endpoint_validation_and_read_only(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=False):
        lic = _planned()
    user = get_user_model().objects.create_superuser("recon_admin", "r@example.com", "pw")
    client = APIClient()
    client.force_authenticate(user)
    url = "/api/sion-planning-rules/license-reconciliation/"
    assert client.get(url).status_code == 400
    assert client.get(url, {"license_id": 99999999}).status_code == 404
    before = LicenseItemPlan.objects.filter(license=lic).count()
    response = client.get(url, {"license_id": lic.pk})
    assert response.status_code == 200, response.data
    assert response.data["license_id"] == lic.pk
    assert LicenseItemPlan.objects.filter(license=lic).count() == before
    assert LicenseDetailsModel.objects.filter(pk=lic.pk).exists()
