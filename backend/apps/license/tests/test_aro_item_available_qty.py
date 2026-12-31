"""DEF-016: outstanding ARO ('AR') allotments reduce item available qty exactly once."""
import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import ARO, DEBIT, GE
from apps.core.models import CompanyModel, HSCodeModel, PurchaseStatus
from apps.core.scripts.calculate_balance import update_balance_values
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx():
    company = CompanyModel.objects.create(iec=f"93{uuid.uuid4().int % 10**8:08d}", name="ARO Co")
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
    lic = LicenseDetailsModel.objects.create(license_number=f"ARO-{uuid.uuid4().hex[:6]}", exporter=company, purchase_status=status,
                                             license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
    LicenseExportItemModel.objects.create(license=lic, cif_fc=D("1000.00"))
    item = LicenseImportItemsModel.objects.create(license=lic, serial_number=1, description="x", hs_code=hs,
                                                  quantity=D("1000"), available_quantity=D("1000"), cif_fc=D("400"))
    return company, item


def _allot(company, item, qty, kind):
    a = AllotmentModel.objects.create(company=company, item_name="x", required_quantity=D(qty), unit_value_per_unit=D("1"), type=kind)
    return a, AllotmentItems.objects.create(allotment=a, item=item, qty=D(qty), cif_fc=D(qty), cif_inr=D(qty))


def _avail(item):
    update_balance_values(item)
    item.refresh_from_db()
    return item.available_quantity


def test_outstanding_aro_reduces_available_qty(ctx):
    company, item = ctx
    _allot(company, item, "20", ARO)
    assert _avail(item) == D("980")
    assert item.debited_quantity == D("20")      # ARO is folded into debited, not allotted
    assert item.allotted_quantity == D("0")


def test_aro_linked_to_boe_is_not_double_counted(ctx):
    company, item = ctx
    a, _ = _allot(company, item, "20", ARO)
    b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number="ARO-B", bill_of_entry_date=date.today(), exchange_rate=D("1"))
    RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type=DEBIT, qty=D("20"), cif_fc=D("20"), cif_inr=D("20"))
    b.allotment.add(a)
    assert _avail(item) == D("980")              # BOE debit only; the realised ARO adds nothing


def test_at_allotment_unchanged(ctx):
    company, item = ctx
    _allot(company, item, "30", "AT")
    assert _avail(item) == D("970")
    assert item.allotted_quantity == D("30")
    assert item.debited_quantity == D("0")


def test_live_engine_deducts_outstanding_aro(ctx):
    from apps.license.services.balance_calculator import ItemBalanceCalculator
    company, item = ctx
    _allot(company, item, "20", ARO)
    _allot(company, item, "30", "AT")
    assert ItemBalanceCalculator.calculate_available_quantity(item) == D("950")
    assert ItemBalanceCalculator.calculate_available_quantity_for_items([item])[item.id] == D("950")
