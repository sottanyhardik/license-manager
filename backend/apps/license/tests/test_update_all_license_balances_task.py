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


@pytest.mark.django_db
def test_task_is_deactivate_only_and_null_boundary_is_100():
    from datetime import date, timedelta
    from decimal import Decimal

    from apps.license.models import LicenseDetailsModel, LicenseExportItemModel

    def make(no, cif, expiry=None):
        lic = LicenseDetailsModel.objects.create(license_number=no, license_expiry_date=expiry)
        LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal(cif), net_quantity=Decimal("1"))
        return lic

    manual_off = make("S18-OFF", "5000")
    manual_off.flags.is_active = False
    manual_off.flags.save(update_fields=["is_active"])
    expired = make("S18-EXP", "5000", date.today() - timedelta(days=1))
    exactly_100 = make("S18-100", "100.00")
    negative = make("S18-NEG", "-50.00")

    update_all_license_balances.apply(args=["all"]).get()

    for lic in (manual_off, expired, exactly_100, negative):
        lic.refresh_from_db()
    assert manual_off.flags.is_active is False  # never reactivated by the task
    assert expired.flags.is_expired is True and expired.flags.is_active is False
    assert exactly_100.flags.is_null is False  # cutoff is strictly "< 100"
    assert negative.balance.balance_cif == Decimal("-50.00") and negative.flags.is_null is True
