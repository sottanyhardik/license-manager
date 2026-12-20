"""Shared fixture builder for the BOE list/detail performance + characterization tests."""
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails, OTH_INVOICE_MARKER
from apps.core.constants import DEBIT
from apps.core.models import CompanyModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.signals import update_license_flags

User = get_user_model()


def _licence(company, number):
    return LicenseDetailsModel.objects.create(
        license_number=number,
        license_date=date(2024, 1, 1),
        license_expiry_date=date(2030, 1, 1),
        exporter=company,
    )


def _item(licence, serial):
    return LicenseImportItemsModel.objects.create(
        license=licence, serial_number=serial, description=f"Item {serial}",
        quantity=Decimal("100000.000"), available_quantity=Decimal("100000.000"),
    )


def _boe(company, number, day, invoice_no=""):
    return BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number=number,
        bill_of_entry_date=date(2025, 1, 1) + timedelta(days=day),
        exchange_rate=Decimal("84.50"), invoice_no=invoice_no,
    )


def _row(boe, item, cif_fc, qty):
    return RowDetails.objects.create(
        bill_of_entry=boe, sr_number=item, transaction_type=DEBIT,
        cif_inr=cif_fc * Decimal("84.5"), cif_fc=cif_fc, qty=qty,
    )


def build_scenario(n=1, tag="S"):
    """Create data scaled by ``n``.

    * n shared-licence BOEs on licence SHARED (3 rows each, 2 items)
    * n multi-licence BOEs spanning SHARED, OVER and OTHER
    * licence OVER is over-utilised (negative balance)
    * one hidden (previous-owner, invoice_no=OTH) BOE on its own licence
    Returns dict(user, boe_ids).
    """
    company = CompanyModel.objects.create(iec=str(uuid.uuid4().int)[:10], name=f"{tag} Co {uuid.uuid4().hex[:4]}")
    shared = _licence(company, f"{tag}0000001")
    over = _licence(company, f"{tag}0000002")
    other = _licence(company, f"{tag}0000003")
    hidden_lic = _licence(company, f"{tag}0000004")
    LicenseExportItemModel.objects.create(license=shared, cif_fc=Decimal("500000.00"))
    LicenseExportItemModel.objects.create(license=over, cif_fc=Decimal("1000.00"))
    LicenseExportItemModel.objects.create(license=other, cif_fc=Decimal("90000.00"))
    LicenseExportItemModel.objects.create(license=hidden_lic, cif_fc=Decimal("50000.00"))
    s1, s2, s3 = _item(shared, 1), _item(shared, 2), _item(shared, 3)
    o1 = _item(over, 1)
    t1 = _item(other, 1)
    h1 = _item(hidden_lic, 1)

    boe_ids = []
    for i in range(n):
        b = _boe(company, f"{tag}SH{i:04d}", i)
        _row(b, s1, Decimal("1000.00") + i, Decimal("10.000"))
        _row(b, s3, Decimal("250.50"), Decimal("5.250"))
        _row(b, s2, Decimal("333.33"), Decimal("7.000"))
        boe_ids.append(b.id)
    for i in range(n):
        b = _boe(company, f"{tag}MX{i:04d}", 100 + i)
        _row(b, s2, Decimal("400.00"), Decimal("4.000"))
        _row(b, o1, Decimal("700.00") + i, Decimal("3.000"))  # drives OVER negative
        _row(b, t1, Decimal("150.25"), Decimal("2.000"))
        boe_ids.append(b.id)
    hb = _boe(company, f"{tag}HID0001", 300, invoice_no=OTH_INVOICE_MARKER)
    _row(hb, h1, Decimal("5000.00"), Decimal("50.000"))
    boe_ids.append(hb.id)
    # Make sure stored licence flags/balances are settled
    for lic in (shared, over, other, hidden_lic):
        update_license_flags(lic)

    user = User.objects.create_user(
        username=f"perf-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:6]}@example.com",
        password="x-testpass-123!", is_superuser=True, is_staff=True,
    )
    return {"user": user, "boe_ids": boe_ids, "licences": [shared, over, other, hidden_lic]}


def build_wide_boe(rows, tag="W"):
    """One BOE with ``rows`` debit rows spread over 3 licences (one item per row)."""
    company = CompanyModel.objects.create(iec=str(uuid.uuid4().int)[:10], name=f"{tag} Co {uuid.uuid4().hex[:4]}")
    lics = []
    for k in range(3):
        lic = _licence(company, f"{tag}{k:07d}")
        LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("100000.00"))
        lics.append(lic)
    boe = _boe(company, f"{tag}BOE0001", 500)
    for r in range(rows):
        item = _item(lics[r % 3], r // 3 + 1)
        _row(boe, item, Decimal("100.00") + r, Decimal("1.000") + r)
    for lic in lics:
        update_license_flags(lic)
    return boe
