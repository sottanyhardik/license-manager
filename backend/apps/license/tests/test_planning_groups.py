from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.core.models import ItemNameModel
from apps.license.models import (
    LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan,
    PlanningGroup, PlanningGroupItem, PlanningGroupVersion,
)


@pytest.mark.django_db
def test_planning_group_keeps_multiple_canonical_products_as_memberships():
    wpc = ItemNameModel.objects.create(name="WPC PLANNING GROUP TEST")
    swp = ItemNameModel.objects.create(name="SWP PLANNING GROUP TEST")

    group = PlanningGroup.objects.create(
        name="MILK PRODUCTS — WPC + SWP TEST",
        planning_mode=PlanningGroup.VALUE_OPTIMIZATION,
        priority=3,
        rate_mode=PlanningGroup.FIXED_RATE,
        owner_approved=True,
    )
    PlanningGroupItem.objects.create(group=group, canonical_item=wpc, priority=1, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=swp, priority=2, rate=Decimal("1.00"))

    assert list(group.items.order_by("priority").values_list("canonical_item__name", flat=True)) == [
        "WPC PLANNING GROUP TEST",
        "SWP PLANNING GROUP TEST",
    ]
    assert group.planning_mode == PlanningGroup.VALUE_OPTIMIZATION


@pytest.mark.django_db
def test_same_canonical_product_cannot_be_added_twice_to_one_active_group():
    item = ItemNameModel.objects.create(name="DUPLICATE MEMBERSHIP TEST")
    group = PlanningGroup.objects.create(name="DUPLICATE GROUP TEST", planning_mode=PlanningGroup.QUANTITY_SPLIT)
    PlanningGroupItem.objects.create(group=group, canonical_item=item)

    with pytest.raises(IntegrityError):
        PlanningGroupItem.objects.create(group=group, canonical_item=item)


@pytest.mark.django_db
def test_planning_group_validates_mode_specific_configuration():
    group = PlanningGroup(
        name="BAD VALUE OPTIMIZATION GROUP TEST",
        planning_mode=PlanningGroup.VALUE_OPTIMIZATION,
        rate_mode=PlanningGroup.FLEXIBLE_RATE,
        min_rate=Decimal("5.00"),
        max_rate=Decimal("3.00"),
    )

    with pytest.raises(ValidationError, match="minimum rate cannot exceed maximum rate"):
        group.full_clean()


@pytest.mark.django_db
def test_planning_group_history_preserves_previous_and_new_snapshots():
    group = PlanningGroup.objects.create(name="HISTORY GROUP TEST", planning_mode=PlanningGroup.PRIORITY_BASED_QUANTITY)
    version = PlanningGroupVersion.objects.create(
        group=group,
        version=1,
        action=PlanningGroupVersion.CREATE,
        previous_snapshot={},
        new_snapshot={"name": group.name, "planning_mode": group.planning_mode},
        reason="initial approval",
    )

    assert version.group == group
    assert version.new_snapshot["planning_mode"] == PlanningGroup.PRIORITY_BASED_QUANTITY
    assert version.reason == "initial approval"



@pytest.mark.django_db
def test_planning_group_rejects_mode_specific_invalid_configuration():
    fixed = PlanningGroup(name="BAD FIXED GROUP TEST", planning_mode=PlanningGroup.FIXED_RATE_SPLIT)
    with pytest.raises(ValidationError, match="requires a fixed rate"):
        fixed.full_clean()

    flexible = PlanningGroup(name="BAD FLEX GROUP TEST", planning_mode=PlanningGroup.FLEXIBLE_RATE_SPLIT)
    with pytest.raises(ValidationError, match="requires minimum and maximum rates"):
        flexible.full_clean()

    quantity = PlanningGroup(name="BAD SPLIT GROUP TEST", planning_mode=PlanningGroup.QUANTITY_SPLIT)
    with pytest.raises(ValidationError, match="requires a split percentage"):
        quantity.full_clean()


@pytest.mark.django_db
def test_planning_group_rejects_invalid_enum_values_at_model_boundary():
    group = PlanningGroup(name="BAD ENUM GROUP TEST", planning_mode="BAD_MODE", rate_mode="BAD_RATE")

    with pytest.raises(ValidationError, match="planning_mode"):
        group.full_clean()


@pytest.mark.django_db
def test_planning_group_item_rejects_item_level_rate_policy_errors():
    item = ItemNameModel.objects.create(name="BAD ITEM RATE TEST")
    group = PlanningGroup.objects.create(name="ITEM RATE GROUP TEST", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)

    fixed = PlanningGroupItem(group=group, canonical_item=item, rate_mode=PlanningGroupItem.FIXED_RATE)
    with pytest.raises(ValidationError, match="requires a rate"):
        fixed.full_clean()

    flexible = PlanningGroupItem(
        group=group,
        canonical_item=item,
        rate_mode=PlanningGroupItem.FLEXIBLE_RATE,
        min_rate=Decimal("4.00"),
        max_rate=Decimal("3.00"),
    )
    with pytest.raises(ValidationError, match="minimum rate cannot exceed maximum rate"):
        flexible.full_clean()


@pytest.mark.django_db
def test_planning_group_version_is_append_only_after_create():
    group = PlanningGroup.objects.create(name="IMMUTABLE HISTORY GROUP TEST", planning_mode=PlanningGroup.QUANTITY_SPLIT)
    version = PlanningGroupVersion.objects.create(
        group=group,
        version=1,
        action=PlanningGroupVersion.CREATE,
        previous_snapshot={},
        new_snapshot={"name": group.name},
    )

    version.reason = "edited"
    with pytest.raises(ValidationError, match="append-only"):
        version.save()

    with pytest.raises(ValidationError, match="append-only"):
        version.delete()

@pytest.mark.django_db
def test_license_item_plan_can_store_nullable_planning_group_provenance():
    license_obj = LicenseDetailsModel.objects.create(license_number="PLAN-GROUP-PROV-001")
    import_item = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Milk powder")
    item = ItemNameModel.objects.create(name="PLAN GROUP PROVENANCE ITEM")
    group = PlanningGroup.objects.create(name="PLAN GROUP PROVENANCE", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    membership = PlanningGroupItem.objects.create(group=group, canonical_item=item, priority=1, rate=Decimal("13.00"))

    plan = LicenseItemPlan.objects.create(
        license=license_obj,
        import_item=import_item,
        item_name=item,
        planning_group=group,
        planning_group_item=membership,
        planned_quantity=Decimal("41.667"),
        planned_cif_fc=Decimal("541.67"),
    )

    plan.refresh_from_db()
    assert plan.planning_group == group
    assert plan.planning_group_item == membership


@pytest.mark.django_db
def test_license_item_plan_serializer_exposes_planning_group_provenance():
    from apps.license.api.serializers.incentive import LicenseItemPlanSerializer

    license_obj = LicenseDetailsModel.objects.create(license_number="PLAN-GROUP-SER-001")
    import_item = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Milk powder")
    item = ItemNameModel.objects.create(name="PLAN GROUP SERIALIZER ITEM")
    group = PlanningGroup.objects.create(name="PLAN GROUP SERIALIZER", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    membership = PlanningGroupItem.objects.create(group=group, canonical_item=item, priority=1, rate=Decimal("13.00"))
    plan = LicenseItemPlan.objects.create(
        license=license_obj,
        import_item=import_item,
        item_name=item,
        planning_group=group,
        planning_group_item=membership,
        planned_quantity=Decimal("10.000"),
        planned_cif_fc=Decimal("130.00"),
    )

    data = LicenseItemPlanSerializer(plan).data

    assert data["planning_group"] == group.pk
    assert data["planning_group_item"] == membership.pk
    assert data["planning_group_name"] == "PLAN GROUP SERIALIZER"
    assert data["planning_group_item_name"] == "PLAN GROUP SERIALIZER ITEM"
