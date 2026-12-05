from decimal import Decimal

import pytest

from apps.core.models import ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, PlanningGroup, PlanningGroupItem
from apps.license.services.planning_group_optimizer import PlanningGroupOptimizer

pytestmark = pytest.mark.django_db


def test_value_optimization_adapter_uses_persisted_group_members_without_hardcoded_products():
    first = ItemNameModel.objects.create(name="ADAPTER HIGH RATE PRODUCT")
    second = ItemNameModel.objects.create(name="ADAPTER LOW RATE PRODUCT")
    group = PlanningGroup.objects.create(
        name="ADAPTER VALUE GROUP",
        planning_mode=PlanningGroup.VALUE_OPTIMIZATION,
        rate_mode=PlanningGroup.FIXED_RATE,
        owner_approved=True,
    )
    first_member = PlanningGroupItem.objects.create(
        group=group, canonical_item=first, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00")
    )
    second_member = PlanningGroupItem.objects.create(
        group=group, canonical_item=second, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00")
    )

    result = PlanningGroupOptimizer.preview_value_optimization(
        group=group,
        total_quantity=Decimal("500.000"),
        total_cif=Decimal("1000.00"),
        entitlements={
            first.pk: {"key": "first-entitlement", "sion_norm": "E1", "max_quantity": Decimal("500.000")},
            second.pk: {"key": "second-entitlement", "sion_norm": "E1", "max_quantity": Decimal("500.000")},
        },
    )

    allocations = {allocation.key: allocation for allocation in result.allocations}
    assert allocations["first-entitlement"].canonical_item_name == "ADAPTER HIGH RATE PRODUCT"
    assert allocations["second-entitlement"].canonical_item_name == "ADAPTER LOW RATE PRODUCT"
    assert allocations["first-entitlement"].quantity == Decimal("41.667")
    assert allocations["second-entitlement"].quantity == Decimal("458.333")
    assert result.utilized_quantity == Decimal("500.000")
    assert result.utilized_cif == Decimal("1000.00")
    assert result.remaining_quantity == Decimal("0.000")
    assert result.remaining_cif == Decimal("0.00")
    assert result.provenance_by_key["first-entitlement"]["planning_group"] == group.pk
    assert result.provenance_by_key["first-entitlement"]["planning_group_item"] == first_member.pk
    assert result.provenance_by_key["second-entitlement"]["planning_group_item"] == second_member.pk


def test_value_optimization_adapter_blocks_ineligible_members_with_reason():
    item = ItemNameModel.objects.create(name="ADAPTER BLOCKED PRODUCT")
    group = PlanningGroup.objects.create(name="ADAPTER BLOCKED GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    PlanningGroupItem.objects.create(group=group, canonical_item=item, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("5.00"))

    result = PlanningGroupOptimizer.preview_value_optimization(
        group=group,
        total_quantity=Decimal("100.000"),
        total_cif=Decimal("500.00"),
        entitlements={item.pk: {"key": "blocked", "sion_norm": "E5", "max_quantity": Decimal("100.000"), "is_eligible": False, "ineligibility_reason": "SION_BLOCKED"}},
    )

    assert result.allocations[0].status == "blocked"
    assert result.allocations[0].reason == "SION_BLOCKED"
    assert result.utilized_quantity == Decimal("0.000")


def test_adapter_can_persist_plan_line_provenance_from_preview_allocation():
    item = ItemNameModel.objects.create(name="ADAPTER PERSIST PRODUCT")
    license_obj = LicenseDetailsModel.objects.create(license_number="ADAPTER-PERSIST-001")
    import_item = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Persist product")
    group = PlanningGroup.objects.create(name="ADAPTER PERSIST GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    member = PlanningGroupItem.objects.create(group=group, canonical_item=item, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("2.00"))

    plan = PlanningGroupOptimizer.create_plan_line_from_allocation(
        license=license_obj,
        import_item=import_item,
        allocation_key="persist-key",
        item_name=item,
        allocation_quantity=Decimal("10.000"),
        allocation_cif=Decimal("20.00"),
        planning_group=group,
        planning_group_item=member,
        provenance={"source": "adapter-test"},
    )

    assert isinstance(plan, LicenseItemPlan)
    assert plan.planning_group == group
    assert plan.planning_group_item == member
    assert plan.allocation_provenance["planning_group"] == group.pk
    assert plan.allocation_provenance["planning_group_item"] == member.pk
    assert plan.allocation_provenance["allocation_key"] == "persist-key"


def test_value_optimization_adapter_can_use_live_entitlement_service():
    high = ItemNameModel.objects.create(name="ADAPTER LIVE HIGH RATE")
    low = ItemNameModel.objects.create(name="ADAPTER LIVE LOW RATE")
    license_obj = LicenseDetailsModel.objects.create(license_number="ADAPTER-LIVE-001")
    high_import = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=1, description="High live", quantity=Decimal("500.000"),
        available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"),
    )
    high_import.items.add(high)
    low_import = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=2, description="Low live", quantity=Decimal("500.000"),
        available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"),
    )
    low_import.items.add(low)
    group = PlanningGroup.objects.create(name="ADAPTER LIVE GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    high_member = PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))

    result = PlanningGroupOptimizer.preview_live_value_optimization(
        group=group, total_quantity=Decimal("500.000"), total_cif=Decimal("1000.00")
    )

    allocations = {allocation.canonical_item_name: allocation for allocation in result.allocations}
    assert allocations["ADAPTER LIVE HIGH RATE"].quantity == Decimal("41.667")
    assert allocations["ADAPTER LIVE LOW RATE"].quantity == Decimal("458.333")
    high_key = allocations["ADAPTER LIVE HIGH RATE"].key
    assert result.provenance_by_key[high_key]["planning_group_item"] == high_member.pk
    assert result.provenance_by_key[high_key]["import_item_id"] == high_import.pk
    assert result.provenance_by_key[high_key]["eligibility_status"] == "ELIGIBLE"
