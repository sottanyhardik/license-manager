"""Unexpected errors return a generic message, never the raw exception text (S-17)."""
from unittest import mock

import pytest
from rest_framework.test import APIClient

SECRET = "boom-secret-internal-detail"


@pytest.fixture
def client():
    from apps.accounts.models import User

    user = User.objects.create_user(username="leak_admin", email="l@example.com", password="x", is_superuser=True, is_staff=True)
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.mark.django_db
def test_planned_report_500_hides_exception_text(client):
    target = "apps.license.api.views.planned_report.PlannedReportView.generate_report"
    with mock.patch(target, side_effect=RuntimeError(SECRET)):
        res = client.get("/api/reports/planned-report/")
    assert res.status_code == 500
    assert SECRET not in res.content.decode()
    assert res.json() == {"error": "An internal error occurred."}


@pytest.mark.django_db
def test_inventory_balance_500_hides_exception_text(client):
    target = "apps.license.api.views.inventory_balance_report.InventoryBalanceReportView.generate_report"
    with mock.patch(target, side_effect=RuntimeError(SECRET)):
        res = client.get("/api/reports/inventory-balance/", {"sion_norm": "E1"})
    assert res.status_code == 500
    assert SECRET not in res.content.decode()
