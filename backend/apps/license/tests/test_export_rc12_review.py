import csv
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.core.models import CompanyModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel


def _lic(num, company, imp, exp):
    lic = LicenseDetailsModel.objects.create(
        license_number=num, license_date=date.today() - timedelta(days=5),
        license_expiry_date=date.today() + timedelta(days=90), exporter=company)
    LicenseImportItemsModel.objects.create(license=lic, serial_number=1, cif_fc=Decimal(imp))
    LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal(exp))
    return lic


@pytest.mark.django_db
def test_lists_only_mismatched_licences_and_is_read_only(tmp_path):
    company = CompanyModel.objects.create(iec="4011112222", name="RC12 Co")
    _lic("RC12-OK", company, "100.00", "100.00")
    _lic("RC12-BAD", company, "150.00", "100.00")
    before = (LicenseDetailsModel.objects.count(), LicenseImportItemsModel.objects.count())
    out = tmp_path / "rc12.csv"
    call_command("export_rc12_review", str(out))
    rows = list(csv.DictReader(out.open()))
    assert [r["license_number"] for r in rows] == ["RC12-BAD"]
    r = rows[0]
    assert (r["company"], r["import_cif_fc_sum"], r["export_cif_fc_sum"], r["difference"]) == (
        "RC12 Co", "150.00", "100.00", "50.00")
    assert before == (LicenseDetailsModel.objects.count(), LicenseImportItemsModel.objects.count())
