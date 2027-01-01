"""Owner decision (2026-11-19): BOTH mapping kinds trigger automatic re-planning through the LicenseReplanRequest pipeline:
(1) import-item <-> item-name master links, (2) the planning target chosen on a BOE / allotment debit. One mapping change = ONE request."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.allotment.models import AllotmentItems
from apps.allotment.tests.test_allotment_query_budgets import company, make_allotment, make_item  # noqa: F401
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.bill_of_entry.serializers import BillOfEntrySerializer
from apps.core.models import ItemNameModel
from apps.license.models import LicenseReplanRequest

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _no_celery():
    with patch("apps.license.tasks.dispatch_replan_requests.delay"):
        yield


def _requests(item):
    return LicenseReplanRequest.objects.filter(license_id=item.license_id)


def _quiet(item):
    """Drop the requests created by fixture setup so only the mapping change is counted."""
    _requests(item).delete()


def test_import_item_mapping_change_enqueues_exactly_one_replan(company):
    item = make_item(company)
    name = ItemNameModel.objects.create(name="MAPPED NAME", is_active=True)
    _quiet(item)
    item.items.set([name])
    assert _requests(item).count() == 1
    assert _requests(item).get().reason == "import_item_mapping_changed"


def test_changing_an_existing_import_item_mapping_enqueues_exactly_one_replan(company):
    item = make_item(company)
    a, b = (ItemNameModel.objects.create(name=n, is_active=True) for n in ("MAP A", "MAP B"))
    item.items.set([a])
    _quiet(item)
    item.items.set([b])  # remove a + add b: two m2m actions, still one coalesced request
    assert _requests(item).count() == 1


def test_allotment_debit_target_change_enqueues_exactly_one_replan(company):
    item = make_item(company, qty="500.000", cif="5000.00")
    allotment = make_allotment(company, 0)
    row = AllotmentItems.objects.create(allotment=allotment, item=item, qty=Decimal("10"), cif_fc=Decimal("100"), cif_inr=Decimal("0"))
    target = ItemNameModel.objects.create(name="TARGET A", is_active=True)
    _quiet(item)
    row.planning_target_item = target
    row.save()
    assert _requests(item).count() == 1


def test_boe_planning_target_change_enqueues_exactly_one_replan(company):
    item = make_item(company, qty="500.000", cif="5000.00")
    boe = BillOfEntryModel.objects.create(company=company, bill_of_entry_number="9991001",
                                          bill_of_entry_date=date(2027, 1, 1), exchange_rate=Decimal("84.50"))
    RowDetails.objects.create(bill_of_entry=boe, sr_number=item, transaction_type="D", qty=Decimal("1"),
                              cif_fc=Decimal("10"), cif_inr=Decimal("845"))
    target = ItemNameModel.objects.create(name="TARGET B", is_active=True)
    _quiet(item)
    s = BillOfEntrySerializer(boe, partial=True, data={"planning_target_item": target.pk})
    assert s.is_valid(), s.errors
    s.save()
    assert _requests(item).count() == 1


def _boe_with_row(company, item, number):
    boe = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=number,
                                          bill_of_entry_date=date(2027, 1, 1), exchange_rate=Decimal("84.50"))
    RowDetails.objects.create(bill_of_entry=boe, sr_number=item, transaction_type="D", qty=Decimal("1"),
                              cif_fc=Decimal("10"), cif_inr=Decimal("845"))
    return boe


def test_boe_planning_target_is_actually_stored_and_can_be_cleared(company):
    # The serializer used to pop planning_target_item and never assign it: the status flipped to MAPPED_EXPLICIT while
    # the chosen target was silently discarded.
    item = make_item(company, qty="500.000", cif="5000.00")
    boe = _boe_with_row(company, item, "9991101")
    target = ItemNameModel.objects.create(name="TARGET C", is_active=True)
    s = BillOfEntrySerializer(boe, partial=True, data={"planning_target_item": target.pk})
    assert s.is_valid(), s.errors
    s.save()
    boe.refresh_from_db()
    assert boe.planning_target_item_id == target.pk and boe.planning_mapping_status == "MAPPED_EXPLICIT"
    s = BillOfEntrySerializer(boe, partial=True, data={"planning_target_item": None})
    assert s.is_valid(), s.errors
    s.save()
    boe.refresh_from_db()
    assert boe.planning_target_item_id is None and boe.planning_mapping_status == "UNMAPPED_AMBIGUOUS"


def _e132_cheese_source(company):
    """A licence whose SION (E132) has configured targets, with a CHEESE-like source row."""
    from apps.core.models import ItemNameModel as IN
    from apps.license.models import LicenseExportItemModel
    from apps.license.tests.e132_real_rules_fixture import make_e132_real_rules
    make_e132_real_rules()
    sion = IN.objects.get(name="CHEESE").sion_norm_class or None
    from apps.core.models import SionNormClassModel
    sion = SionNormClassModel.objects.get(norm_class="E132")
    IN.objects.filter(name__in=["CHEESE", "PALM KERNEL OIL"]).update(sion_norm_class=sion)
    item = make_item(company, qty="500.000", cif="5000.00")
    LicenseExportItemModel.objects.filter(license=item.license).update(norm_class=sion)
    from apps.license.models import LicenseImportItemsModel
    from apps.core.models import HSCodeModel
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="04069000")
    LicenseImportItemsModel.objects.filter(pk=item.pk).update(hs_code=hs, description="CHEESE 0406")
    return LicenseImportItemsModel.objects.get(pk=item.pk), IN.objects.get(name="CHEESE"), IN.objects.get(name="PALM KERNEL OIL")


def test_boe_explicit_target_conflicting_with_configured_targets_is_rejected(company):
    item, cheese, pko = _e132_cheese_source(company)
    boe = _boe_with_row(company, item, "9991201")
    bad = BillOfEntrySerializer(boe, partial=True, data={"planning_target_item": pko.pk})
    assert bad.is_valid(), bad.errors
    from rest_framework.exceptions import ValidationError
    with pytest.raises(ValidationError):
        bad.save()
    boe.refresh_from_db()
    assert boe.planning_target_item_id is None  # rolled back
    ok = BillOfEntrySerializer(boe, partial=True, data={"planning_target_item": cheese.pk})
    assert ok.is_valid(), ok.errors
    ok.save()
    boe.refresh_from_db()
    assert boe.planning_target_item_id == cheese.pk


def test_boe_explicit_target_is_accepted_when_the_source_has_no_configured_targets(company):
    # HSN/SION "Not verified" policy: missing context is not a conflict; only a real conflict blocks.
    item = make_item(company, qty="500.000", cif="5000.00")
    boe = _boe_with_row(company, item, "9991301")
    target = ItemNameModel.objects.create(name="TARGET D", is_active=True)
    s = BillOfEntrySerializer(boe, partial=True, data={"planning_target_item": target.pk})
    assert s.is_valid(), s.errors
    s.save()
    boe.refresh_from_db()
    assert boe.planning_target_item_id == target.pk
