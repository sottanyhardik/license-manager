"""Increment 3: trade create must not un-hide a hidden BOE (C-06); invoice numbering is serialised (C-07)."""
import threading
import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.bill_of_entry.models import OTH_INVOICE_MARKER, BillOfEntryModel
from apps.bill_of_entry.services.boe_service import hide_boe
from apps.trade.models import LicenseTrade, get_next_invoice_number


@pytest.mark.django_db
def test_trade_create_does_not_unhide_or_restamp_hidden_boe(admin_user, test_company, test_company_2):
    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel
    lic = LicenseDetailsModel.objects.create(license_number="INV3-LIC", individual_item_cif_override=True)
    item = LicenseImportItemsModel.objects.create(license=lic, serial_number=1, quantity=Decimal("1000.000"),
                                                  available_quantity=Decimal("1000.000"), cif_fc=Decimal("100000.00"))
    boe = BillOfEntryModel.objects.create(
        company=test_company, bill_of_entry_number=str(uuid.uuid4().int)[:9], bill_of_entry_date=datetime.now().date(),
        exchange_rate=Decimal("84.5"), invoice_no="OLD-1")
    hide_boe(boe, user=admin_user, reason="previous owner")
    visible = BillOfEntryModel.objects.create(
        company=test_company, bill_of_entry_number=str(uuid.uuid4().int)[:9], bill_of_entry_date=datetime.now().date(),
        exchange_rate=Decimal("84.5"))
    c = APIClient(); c.force_authenticate(admin_user)
    r = c.post("/api/trades/", {
        "direction": "SALE", "license_type": "DFIA", "from_company": test_company.pk, "to_company": test_company_2.pk,
        "invoice_number": "LM/2026-27/9001", "invoice_date": date(2027, 1, 1).isoformat(),
        "lines": [{"mode": "QTY", "qty_kg": "10", "rate_inr_per_kg": "10", "sr_number": item.pk}],
        "boes": [boe.pk, visible.pk]}, format="json")
    assert r.status_code == 201, r.data
    boe.refresh_from_db(); visible.refresh_from_db()
    assert boe.invoice_no == OTH_INVOICE_MARKER          # still hidden, history intact
    assert visible.invoice_no == "LM/2026-27/9001"       # normal BOEs are still stamped


@pytest.mark.django_db
def test_next_invoice_number_sequences_and_skips_gaps(test_company):
    for n in (1, 3):
        LicenseTrade.objects.create(direction="SALE", from_company=test_company, invoice_number=f"TC/2026-27/{n:04d}",
                                    invoice_date=date(2026, 8, 1))
    assert get_next_invoice_number("SALE", "Test Co", date(2026, 8, 1)).endswith("/0004")


@pytest.mark.django_db(transaction=True)
def test_concurrent_generators_never_share_a_number_when_caller_commits_in_same_txn(test_company):
    """Each worker generates and inserts in ONE transaction, as the copy workflow does."""
    from django.db import transaction
    out, errs = [], []

    def worker():
        try:
            with transaction.atomic():
                n = get_next_invoice_number("SALE", "Lock Co", date(2026, 8, 1))
                LicenseTrade.objects.create(direction="SALE", from_company=test_company, invoice_number=n,
                                            invoice_date=date(2026, 8, 1))
                out.append(n)
        except Exception as e:  # pragma: no cover
            errs.append(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not errs, errs
    assert len(set(out)) == 6, out
