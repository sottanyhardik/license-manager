import pytest
from apps.license.tasks import update_all_license_balances
@pytest.mark.django_db
def test_task_runs_empty():
    r = update_all_license_balances.apply(args=["all"]).get()
    assert r["status"] == "success"


@pytest.mark.django_db
def test_task_stores_balance_and_flags_null_below_100():
    from decimal import Decimal

    from apps.license.models import LicenseDetailsModel, LicenseExportItemModel

    low = LicenseDetailsModel.objects.create(license_number="S18-LOW")
    LicenseExportItemModel.objects.create(license=low, cif_fc=Decimal("99.00"), net_quantity=Decimal("1"))
    ok = LicenseDetailsModel.objects.create(license_number="S18-OK")
    LicenseExportItemModel.objects.create(license=ok, cif_fc=Decimal("150.00"), net_quantity=Decimal("1"))

    r = update_all_license_balances.apply(args=["all"]).get()

    assert r["errors"] == 0
    low.refresh_from_db(); ok.refresh_from_db()
    assert low.balance.balance_cif == Decimal("99.00") and low.flags.is_null is True
    assert ok.balance.balance_cif == Decimal("150.00") and ok.flags.is_null is False
