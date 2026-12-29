"""Query-count bounds for the Item Report (JSON + Excel): must not grow with row count."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, LicenseTransferModel
from apps.license.views.item_report import ItemReportView


def _build(n_licences, items_per_licence=3):
    exporter, _ = CompanyModel.objects.get_or_create(iec="3999999999", defaults={"name": "Q Exporter"})
    other, _ = CompanyModel.objects.get_or_create(iec="3999999998", defaults={"name": "Q Other"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="19053100", defaults={"product_description": "Biscuits"})
    names = [ItemNameModel.objects.get_or_create(name=f"Q Item {i}")[0] for i in range(3)]
    for l in range(n_licences):
        lic = LicenseDetailsModel.objects.create(
            license_number=f"QRY-{n_licences}-{l}", license_date=date.today() - timedelta(days=60),
            license_expiry_date=date.today() + timedelta(days=30 + l), exporter=exporter,
        )
        LicenseTransferModel.objects.create(
            license=lic, from_company=exporter, to_company=other, transfer_date=date.today(),
        )
        for s in range(1, items_per_licence + 1):
            it = LicenseImportItemsModel.objects.create(
                license=lic, serial_number=s, description=f"d{s}", hs_code=hs, quantity=Decimal("100"),
                available_quantity=Decimal("50"), available_value=Decimal("500"), cif_fc=Decimal("100"),
            )
            it.items.set(names[: s])
            LicenseItemPlan.objects.create(
                license=lic, import_item=it, item_name=names[0], planned_quantity=Decimal("5"),
                planned_cif_fc=Decimal("5"),
            )


def _count(fmt_excel):
    view = ItemReportView()
    with CaptureQueriesContext(connection) as ctx:
        data = view.generate_report(min_balance=0)
        if fmt_excel:
            view.export_to_excel(data)
    return len(ctx), sum(float(q["time"]) for q in ctx.captured_queries) * 1000, data["total_items"]


@pytest.mark.django_db
@pytest.mark.parametrize("excel", [False, True])
def test_item_report_query_count_is_flat(excel):
    _build(1)
    q1, ms1, n1 = _count(excel)
    _build(20)
    q20, ms20, n20 = _count(excel)
    print(f"\nITEMREPORT excel={excel}: N=1 rows={n1} q={q1} ms={ms1:.1f} | N=21 rows={n20} q={q20} ms={ms20:.1f}")
    assert q20 <= q1 + 2, (q1, q20)
