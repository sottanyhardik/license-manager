from decimal import Decimal

import pytest
from django.utils import timezone
from uuid import uuid4

from apps.core.models import HSCodeModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, PlanningGroup, PlanningGroupItem
from apps.license.services.planning_entitlement import PlanningEntitlementService
from apps.trade.models import LicenseTrade, LicenseTradeLine

pytestmark = pytest.mark.django_db


def _head():
    return HeadSIONNormsModel.objects.create(name=f"ENTITLEMENT TEST HEAD {uuid4()}")


def _sion(norm_class="E1", description="Permits mapped input"):
    return SionNormClassModel.objects.create(head_norm=_head(), norm_class=norm_class, description=description, is_active=True)


def _license(number="ENTITLEMENT-001"):
    return LicenseDetailsModel.objects.create(license_number=number)


def _import_item(*, license_obj=None, item=None, hs_code="01234567", description="Original source", quantity="100.000", cif="250.00", debited="0.000", allotted="0.000", sion=None):
    hs = HSCodeModel.objects.create(hs_code=hs_code, product_description=description)
    row = LicenseImportItemsModel.objects.create(
        license=license_obj or _license(),
        serial_number=1,
        hs_code=hs,
        description=description,
        quantity=Decimal(quantity),
        available_quantity=Decimal(quantity),
        cif_fc=Decimal(cif),
        available_value=Decimal(cif),
        debited_quantity=Decimal(debited),
        allotted_quantity=Decimal(allotted),
    )
    if item is not None:
        row.items.add(item)
    if sion is not None:
        row.license.export_license.create(description="Export", item=item, norm_class=sion)
    return row


def test_entitlement_result_preserves_hsn_description_and_canonical_identity():
    canonical = ItemNameModel.objects.create(name="LEADING ZERO PRODUCT")
    row = _import_item(item=canonical, hs_code="01234567", description="Original Mixed Case Product")

    result = PlanningEntitlementService().for_import_item(row, canonical_item=canonical)

    assert result.import_item_id == row.pk
    assert result.license_id == row.license_id
    assert result.canonical_item_id == canonical.pk
    assert result.canonical_item_name == "LEADING ZERO PRODUCT"
    assert result.hsn == "01234567"
    assert result.original_description == "Original Mixed Case Product"
    assert result.total_quantity == Decimal("100.000")
    assert result.total_cif == Decimal("250.00")


def test_entitlement_available_quantity_uses_sys_od_001_components():
    canonical = ItemNameModel.objects.create(name="SYS OD PRODUCT")
    row = _import_item(item=canonical, quantity="100.000", cif="500.00", debited="20.000", allotted="30.000")
    row.available_quantity = Decimal("999.000")
    row.save(update_fields=["available_quantity"])

    result = PlanningEntitlementService().for_import_item(row, canonical_item=canonical)

    assert result.debited_quantity == Decimal("20.000")
    assert result.outstanding_allotted_quantity == Decimal("30.000")
    assert result.direct_sale_quantity == Decimal("0.000")
    assert result.available_quantity == Decimal("50.000")
    assert "STORED_AVAILABLE_QUANTITY_MISMATCH" in result.warnings


def test_food_flavour_is_visible_but_blocked_from_planning():
    food_flavour = ItemNameModel.objects.create(name="Food Flavour")
    row = _import_item(item=food_flavour, quantity="25.000", cif="125.00")

    result = PlanningEntitlementService().for_import_item(row, canonical_item=food_flavour)

    assert result.eligibility_status == PlanningEntitlementService.BLOCKED
    assert "OWNER_EXCLUDED_FROM_PLANNING" in result.blocking_reasons
    assert result.available_quantity == Decimal("25.000")
    assert result.available_cif == Decimal("125.00")


def test_dietary_fibre_e5_blocks_only_when_required_0802_reference_is_absent():
    dietary_fibre = ItemNameModel.objects.create(name=f"DIETARY FIBRE {uuid4()}")
    blocked_sion = _sion("E5", "Permits dietary fibre under unrelated input condition")
    allowed_sion = _sion("E5-OK", "Permits dietary fibre with 0802 reference")
    blocked_row = _import_item(item=dietary_fibre, description="Dietary Fibre Inulin", sion=blocked_sion)
    allowed_row = _import_item(license_obj=_license("ENTITLEMENT-002"), item=dietary_fibre, hs_code="11082000", description="Dietary Fibre Inulin", sion=allowed_sion)

    service = PlanningEntitlementService()
    blocked = service.for_import_item(blocked_row, canonical_item=dietary_fibre)
    allowed = service.for_import_item(allowed_row, canonical_item=dietary_fibre)

    assert blocked.eligibility_status == PlanningEntitlementService.BLOCKED
    assert "SION_E5_DESCRIPTION_DOES_NOT_COVER_REQUIRED_0802_REFERENCE" in blocked.blocking_reasons
    assert allowed.eligibility_status == PlanningEntitlementService.ELIGIBLE
    assert allowed.blocking_reasons == []


def test_service_builds_value_optimizer_entitlements_from_live_results():
    high = ItemNameModel.objects.create(name="LIVE HIGH RATE")
    low = ItemNameModel.objects.create(name="LIVE LOW RATE")
    group = PlanningGroup.objects.create(name="LIVE VALUE GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    _import_item(item=high, hs_code="35022000", quantity="500.000", cif="1000.00", sion=_sion("E1", "WPC allowed"))
    _import_item(license_obj=_license("ENTITLEMENT-003"), item=low, hs_code="04041010", quantity="500.000", cif="1000.00", sion=_sion("E2", "SWP allowed"))

    entitlements = PlanningEntitlementService().optimizer_entitlements_for_group(group)

    assert set(entitlements) == {high.pk, low.pk}
    assert entitlements[high.pk]["max_quantity"] == Decimal("500.000")
    assert entitlements[low.pk]["max_quantity"] == Decimal("500.000")
    assert entitlements[high.pk]["is_eligible"] is True
    assert entitlements[low.pk]["is_eligible"] is True
    assert entitlements[high.pk]["calculated_at"] <= timezone.now().isoformat()


def test_entitlement_subtracts_direct_sale_trade_lines_without_boe():
    canonical = ItemNameModel.objects.create(name=f"DIRECT SALE PRODUCT {uuid4()}")
    row = _import_item(item=canonical, quantity="100.000", cif="500.00")
    sale = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, invoice_number=f"DS-{uuid4()}")
    LicenseTradeLine.objects.create(
        trade=sale, sr_number=row, qty_kg=Decimal("12.3456"), cif_fc=Decimal("61.73")
    )

    result = PlanningEntitlementService().for_import_item(row, canonical_item=canonical)

    assert result.direct_sale_quantity == Decimal("12.346")
    assert result.direct_sale_cif == Decimal("61.73")
    assert result.available_quantity == Decimal("87.654")
    assert result.available_cif == Decimal("438.27")
    assert "DIRECT_SALE_SOURCE_VERIFIED" in result.warnings


def test_entitlement_marks_missing_direct_sale_source_when_cached_balance_implies_untraced_consumption():
    canonical = ItemNameModel.objects.create(name=f"MISSING DIRECT SALE SOURCE {uuid4()}")
    row = _import_item(item=canonical, quantity="100.000", cif="500.00")
    row.available_quantity = Decimal("90.000")
    row.save(update_fields=["available_quantity"])

    result = PlanningEntitlementService().for_import_item(row, canonical_item=canonical)

    assert result.direct_sale_quantity == Decimal("0.000")
    assert result.direct_sale_source_status == "INCOMPLETE"
    assert "MISSING_DIRECT_SALE_SOURCE" in result.warnings
    assert "DIRECT_SALE_SOURCE_VERIFIED" not in result.warnings


def test_entitlement_verified_zero_direct_sale_has_explicit_source_status():
    canonical = ItemNameModel.objects.create(name=f"ZERO DIRECT SALE SOURCE {uuid4()}")
    row = _import_item(item=canonical, quantity="100.000", cif="500.00")

    result = PlanningEntitlementService().for_import_item(row, canonical_item=canonical)

    assert result.direct_sale_quantity == Decimal("0.000")
    assert result.direct_sale_source_status == "VERIFIED_ZERO"
    assert "DIRECT_SALE_SOURCE_VERIFIED_ZERO" in result.warnings
