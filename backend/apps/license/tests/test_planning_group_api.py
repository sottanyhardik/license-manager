from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.models import HSCodeModel, ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, PlanningGroup, PlanningGroupItem, PlanningGroupVersion

pytestmark = pytest.mark.django_db


def _client(role="LICENSE_MANAGER", username="planning-group-api-user"):
    user = get_user_model().objects.create_user(username=username)
    if role:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    client = APIClient()
    client.force_authenticate(user)
    return client, user


def _item(name):
    return ItemNameModel.objects.create(name=name)


def test_planning_group_api_creates_group_with_memberships_and_history():
    wpc = _item("API WPC")
    swp = _item("API SWP")
    client, _ = _client()

    response = client.post(
        reverse("license:planning-groups-list"),
        {
            "name": "API MILK PRODUCTS",
            "description": "Owner-configured WPC and SWP commercial group",
            "planning_mode": PlanningGroup.VALUE_OPTIMIZATION,
            "priority": 3,
            "rate_mode": PlanningGroup.FIXED_RATE,
            "owner_approved": True,
            "items": [
                {"canonical_item": wpc.pk, "priority": 1, "rate_mode": PlanningGroupItem.FIXED_RATE, "rate": "13.00"},
                {"canonical_item": swp.pk, "priority": 2, "rate_mode": PlanningGroupItem.FIXED_RATE, "rate": "1.00"},
            ],
            "change_reason": "initial owner approval",
        },
        format="json",
    )

    assert response.status_code == 201, response.json()
    group = PlanningGroup.objects.get(name="API MILK PRODUCTS")
    assert list(group.items.order_by("priority").values_list("canonical_item_id", "rate")) == [
        (wpc.pk, Decimal("13.00")),
        (swp.pk, Decimal("1.00")),
    ]
    version = PlanningGroupVersion.objects.get(group=group, version=1)
    assert version.action == PlanningGroupVersion.CREATE
    assert version.reason == "initial owner approval"
    assert version.previous_snapshot == {}
    assert version.new_snapshot["planning_mode"] == PlanningGroup.VALUE_OPTIMIZATION
    assert [item["canonical_item"] for item in version.new_snapshot["items"]] == [wpc.pk, swp.pk]


def test_planning_group_api_rejects_duplicate_memberships():
    item = _item("API DUPLICATE PRODUCT")
    client, _ = _client()

    response = client.post(
        reverse("license:planning-groups-list"),
        {
            "name": "API DUPLICATE GROUP",
            "planning_mode": PlanningGroup.VALUE_OPTIMIZATION,
            "items": [
                {"canonical_item": item.pk, "priority": 1},
                {"canonical_item": item.pk, "priority": 2},
            ],
        },
        format="json",
    )

    assert response.status_code == 400
    assert "items" in response.json()
    assert not PlanningGroup.objects.filter(name="API DUPLICATE GROUP").exists()


def test_planning_group_api_updates_memberships_transactionally_with_history():
    wpc = _item("API UPDATE WPC")
    swp = _item("API UPDATE SWP")
    pko = _item("API UPDATE PKO")
    group = PlanningGroup.objects.create(
        name="API UPDATE GROUP",
        planning_mode=PlanningGroup.VALUE_OPTIMIZATION,
        priority=5,
        rate_mode=PlanningGroup.FIXED_RATE,
    )
    PlanningGroupItem.objects.create(group=group, canonical_item=wpc, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=swp, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    PlanningGroupVersion.objects.create(group=group, version=1, action=PlanningGroupVersion.CREATE, new_snapshot={"name": group.name})
    client, _ = _client(username="planning-group-api-updater")

    response = client.patch(
        reverse("license:planning-groups-detail", args=[group.pk]),
        {
            "priority": 1,
            "items": [
                {"canonical_item": pko.pk, "priority": 1, "rate_mode": PlanningGroupItem.FIXED_RATE, "rate": "2.30"},
            ],
            "change_reason": "replace with approved priority item",
        },
        format="json",
    )

    assert response.status_code == 200, response.json()
    group.refresh_from_db()
    assert group.priority == 1
    assert list(group.items.filter(is_active=True).values_list("canonical_item_id", flat=True)) == [pko.pk]
    assert group.items.filter(canonical_item=wpc, is_active=True).count() == 0
    assert group.items.filter(canonical_item=swp, is_active=True).count() == 0
    version = PlanningGroupVersion.objects.get(group=group, version=2)
    assert version.action == PlanningGroupVersion.REVISE
    assert version.reason == "replace with approved priority item"
    assert [item["canonical_item"] for item in version.previous_snapshot["items"]] == [wpc.pk, swp.pk]
    assert [item["canonical_item"] for item in version.new_snapshot["items"]] == [pko.pk]


def test_planning_group_api_lists_with_canonical_item_details_and_filters():
    olive = _item("API OLIVE OIL")
    sunflower = _item("API SUNFLOWER OIL")
    group = PlanningGroup.objects.create(
        name="API OLIVE + SUNFLOWER",
        planning_mode=PlanningGroup.QUANTITY_SPLIT,
        split_percentage=Decimal("50.00"),
        priority=2,
        owner_approved=True,
    )
    PlanningGroupItem.objects.create(group=group, canonical_item=olive, priority=1, split_percentage=Decimal("50.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=sunflower, priority=2, split_percentage=Decimal("50.00"))
    PlanningGroup.objects.create(name="API INACTIVE GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, is_active=False)
    client, _ = _client(role="LICENSE_VIEWER", username="planning-group-api-viewer")

    response = client.get(reverse("license:planning-groups-list"), {"is_active": "true", "search": "sunflower"})

    assert response.status_code == 200
    rows = response.json().get("results", response.json())
    assert [row["name"] for row in rows] == ["API OLIVE + SUNFLOWER"]
    assert rows[0]["items"][1]["canonical_item_name"] == "API SUNFLOWER OIL"


def test_planning_group_api_exposes_append_only_history():
    group = PlanningGroup.objects.create(name="API HISTORY GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    PlanningGroupVersion.objects.create(group=group, version=1, action=PlanningGroupVersion.CREATE, new_snapshot={"name": group.name})
    client, _ = _client(role="LICENSE_VIEWER", username="planning-group-api-history-viewer")

    response = client.get(reverse("license:planning-groups-versions", args=[group.pk]))

    assert response.status_code == 200
    rows = response.json().get("results", response.json())
    assert rows[0]["version"] == 1
    assert rows[0]["action"] == PlanningGroupVersion.CREATE


def test_planning_group_api_hides_inactive_memberships_after_update_and_search():
    old = _item("API REMOVED PRODUCT")
    new = _item("API ACTIVE PRODUCT")
    group = PlanningGroup.objects.create(name="API ACTIVE MEMBERSHIP GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    PlanningGroupItem.objects.create(group=group, canonical_item=old, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("4.00"))
    client, _ = _client(username="planning-group-api-active-only")

    patch = client.patch(
        reverse("license:planning-groups-detail", args=[group.pk]),
        {"items": [{"canonical_item": new.pk, "priority": 1, "rate_mode": PlanningGroupItem.FIXED_RATE, "rate": "5.00"}]},
        format="json",
    )
    detail = client.get(reverse("license:planning-groups-detail", args=[group.pk]))
    removed_search = client.get(reverse("license:planning-groups-list"), {"search": "REMOVED PRODUCT"})

    assert patch.status_code == 200, patch.json()
    assert [row["canonical_item"] for row in detail.json()["items"]] == [new.pk]
    assert removed_search.json().get("results", removed_search.json()) == []


def test_planning_group_api_rejects_duplicate_normalized_canonical_names():
    first = _item("API NORMALIZED DUPLICATE")
    second = _item("api normalized duplicate")
    client, _ = _client(username="planning-group-api-normalized-duplicate")

    response = client.post(
        reverse("license:planning-groups-list"),
        {
            "name": "API NORMALIZED DUPLICATE GROUP",
            "planning_mode": PlanningGroup.VALUE_OPTIMIZATION,
            "items": [
                {"canonical_item": first.pk, "priority": 1},
                {"canonical_item": second.pk, "priority": 2},
            ],
        },
        format="json",
    )

    assert response.status_code == 400
    assert "items" in response.json()


def test_planning_group_api_disallows_delete_and_preserves_group():
    group = PlanningGroup.objects.create(name="API DELETE PROTECTED GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    client, _ = _client(username="planning-group-api-delete")

    response = client.delete(reverse("license:planning-groups-detail", args=[group.pk]))

    assert response.status_code == 405
    assert PlanningGroup.objects.filter(pk=group.pk).exists()


def test_planning_group_serializer_locks_group_when_creating_next_version(monkeypatch):
    from apps.license.api.serializers.planning_group import PlanningGroupSerializer

    group = PlanningGroup.objects.create(name="API VERSION LOCK GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION)
    PlanningGroupVersion.objects.create(group=group, version=1, action=PlanningGroupVersion.CREATE, new_snapshot={"name": group.name})
    calls = []
    original = PlanningGroup.objects.select_for_update

    def spy_select_for_update(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(PlanningGroup.objects, "select_for_update", spy_select_for_update)

    serializer = PlanningGroupSerializer(instance=group, data={"priority": 2}, partial=True)
    assert serializer.is_valid(), serializer.errors
    serializer.save()

    assert calls
    assert list(group.versions.order_by("version").values_list("version", flat=True)) == [1, 2]


def test_planning_group_api_previews_live_value_optimization_without_persisting_plan_lines():
    high = _item("API PREVIEW HIGH RATE")
    low = _item("API PREVIEW LOW RATE")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-PREVIEW-001")
    hs_high = HSCodeModel.objects.create(hs_code="35022000")
    hs_low = HSCodeModel.objects.create(hs_code="04041010")
    high_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=1, hs_code=hs_high, description="Preview WPC",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"),
    )
    low_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=2, hs_code=hs_low, description="Preview SWP",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"),
    )
    high_row.items.add(high)
    low_row.items.add(low)
    group = PlanningGroup.objects.create(name="API PREVIEW GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    high_member = PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-preview")

    response = client.post(
        reverse("license:planning-groups-preview", args=[group.pk]),
        {"total_quantity": "500.000", "total_cif": "1000.00"},
        format="json",
    )

    assert response.status_code == 200, response.json()
    payload = response.json()
    assert payload["planning_group"] == group.pk
    assert payload["utilized_quantity"] == "500.000"
    assert payload["utilized_cif"] == "1000.00"
    by_name = {row["canonical_item_name"]: row for row in payload["allocations"]}
    assert by_name["API PREVIEW HIGH RATE"]["quantity"] == "41.667"
    assert by_name["API PREVIEW HIGH RATE"]["provenance"]["import_item_id"] == high_row.pk
    assert by_name["API PREVIEW HIGH RATE"]["provenance"]["planning_group_item"] == high_member.pk
    assert by_name["API PREVIEW LOW RATE"]["quantity"] == "458.333"
    assert LicenseItemPlan.objects.filter(planning_group=group).count() == 0



def test_planning_group_preview_exposes_direct_sale_source_completeness_in_provenance():
    product = _item("API DIRECT SALE SOURCE STATUS")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-DS-SOURCE-001")
    import_row = LicenseImportItemsModel.objects.create(
        license=license_obj,
        serial_number=1,
        description="Direct sale source status item",
        quantity=Decimal("100.000"),
        available_quantity=Decimal("90.000"),
        cif_fc=Decimal("1000.00"),
        available_value=Decimal("900.00"),
    )
    import_row.items.add(product)
    group = PlanningGroup.objects.create(
        name="API DIRECT SALE SOURCE STATUS GROUP",
        planning_mode=PlanningGroup.PRIORITY_BASED_QUANTITY,
        owner_approved=True,
    )
    PlanningGroupItem.objects.create(
        group=group,
        canonical_item=product,
        priority=1,
        rate_mode=PlanningGroupItem.FIXED_RATE,
        rate=Decimal("10.00"),
    )
    client, _ = _client(username="planning-group-api-direct-sale-source")

    response = client.post(
        reverse("license:planning-groups-preview", args=[group.pk]),
        {"total_quantity": "90.000", "total_cif": "900.00"},
        format="json",
    )

    assert response.status_code == 200, response.json()
    allocation = response.json()["allocations"][0]
    assert allocation["provenance"]["direct_sale_source_status"] == "INCOMPLETE"
    assert allocation["provenance"]["source_transaction_refs"]["direct_sale_lines"] == []
    assert "MISSING_DIRECT_SALE_SOURCE" in allocation["provenance"]["warnings"]


def _preview_fingerprint(client, group, total_quantity="500.000", total_cif="1000.00"):
    response = client.post(
        reverse("license:planning-groups-preview", args=[group.pk]),
        {"total_quantity": total_quantity, "total_cif": total_cif},
        format="json",
    )
    assert response.status_code == 200, response.json()
    return response.json()["input_fingerprint"]




def test_planning_group_api_previews_and_confirms_priority_based_quantity_mode():
    first = _item("API PRIORITY FIRST")
    second = _item("API PRIORITY SECOND")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-PRIORITY-001")
    first_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Priority First", quantity=Decimal("300.000"), available_quantity=Decimal("300.000"), cif_fc=Decimal("600.00"), available_value=Decimal("600.00"))
    second_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=2, description="Priority Second", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("500.00"), available_value=Decimal("500.00"))
    first_row.items.add(first)
    second_row.items.add(second)
    group = PlanningGroup.objects.create(name="API PRIORITY GROUP", planning_mode=PlanningGroup.PRIORITY_BASED_QUANTITY, owner_approved=True)
    PlanningGroupItem.objects.create(group=group, canonical_item=first, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("2.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=second, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-priority")

    preview = client.post(reverse("license:planning-groups-preview", args=[group.pk]), {"total_quantity": "500.000", "total_cif": "800.00"}, format="json")
    confirm = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), {"total_quantity": "500.000", "total_cif": "800.00", "preview_fingerprint": preview.json()["input_fingerprint"], "idempotency_key": "priority-001"}, format="json")

    assert preview.status_code == 200, preview.json()
    by_name = {row["canonical_item_name"]: row for row in preview.json()["allocations"]}
    assert by_name["API PRIORITY FIRST"]["quantity"] == "300.000"
    assert by_name["API PRIORITY FIRST"]["cif"] == "600.00"
    assert by_name["API PRIORITY SECOND"]["quantity"] == "200.000"
    assert by_name["API PRIORITY SECOND"]["cif"] == "200.00"
    assert confirm.status_code == 201, confirm.json()
    plans = {plan.item_name.name: plan for plan in LicenseItemPlan.objects.filter(planning_group=group).select_related("item_name")}
    assert plans["API PRIORITY FIRST"].planned_quantity == Decimal("300.000")
    assert plans["API PRIORITY SECOND"].planned_quantity == Decimal("200.000")

def test_planning_group_api_previews_and_confirms_quantity_split_mode():
    first = _item("API QUANTITY SPLIT FIRST")
    second = _item("API QUANTITY SPLIT SECOND")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-QS-001")
    first_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="QS First", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("850.00"), available_value=Decimal("850.00"))
    second_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=2, description="QS Second", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1150.00"), available_value=Decimal("1150.00"))
    first_row.items.add(first)
    second_row.items.add(second)
    group = PlanningGroup.objects.create(name="API QUANTITY SPLIT GROUP", planning_mode=PlanningGroup.QUANTITY_SPLIT, owner_approved=True)
    first_member = PlanningGroupItem.objects.create(group=group, canonical_item=first, priority=1, split_percentage=Decimal("50.00"), rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.70"))
    second_member = PlanningGroupItem.objects.create(group=group, canonical_item=second, priority=2, split_percentage=Decimal("50.00"), rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("2.30"))
    client, _ = _client(username="planning-group-api-quantity-split")

    preview = client.post(reverse("license:planning-groups-preview", args=[group.pk]), {"total_quantity": "1000.000", "total_cif": "2000.00"}, format="json")
    confirm = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), {"total_quantity": "1000.000", "total_cif": "2000.00", "preview_fingerprint": preview.json()["input_fingerprint"], "idempotency_key": "qs-001"}, format="json")

    assert preview.status_code == 200, preview.json()
    by_name = {row["canonical_item_name"]: row for row in preview.json()["allocations"]}
    assert by_name["API QUANTITY SPLIT FIRST"]["quantity"] == "500.000"
    assert by_name["API QUANTITY SPLIT FIRST"]["cif"] == "850.00"
    assert by_name["API QUANTITY SPLIT FIRST"]["provenance"]["planning_group_item"] == first_member.pk
    assert by_name["API QUANTITY SPLIT SECOND"]["quantity"] == "500.000"
    assert by_name["API QUANTITY SPLIT SECOND"]["cif"] == "1150.00"
    assert by_name["API QUANTITY SPLIT SECOND"]["provenance"]["planning_group_item"] == second_member.pk
    assert confirm.status_code == 201, confirm.json()
    plans = {plan.item_name.name: plan for plan in LicenseItemPlan.objects.filter(planning_group=group).select_related("item_name")}
    assert plans["API QUANTITY SPLIT FIRST"].planned_quantity == Decimal("500.000")
    assert plans["API QUANTITY SPLIT FIRST"].planned_cif_fc == Decimal("850.00")
    assert plans["API QUANTITY SPLIT SECOND"].planned_quantity == Decimal("500.000")
    assert plans["API QUANTITY SPLIT SECOND"].planned_cif_fc == Decimal("1150.00")


def test_planning_group_api_fixed_rate_split_inherits_group_rate_and_idempotently_confirms():
    first = _item("API FIXED INHERIT FIRST")
    second = _item("API FIXED INHERIT SECOND")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-FIXED-INHERIT-001")
    first_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=1, description="Fixed First",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("850.00"), available_value=Decimal("850.00"),
    )
    second_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=2, description="Fixed Second",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("850.00"), available_value=Decimal("850.00"),
    )
    first_row.items.add(first)
    second_row.items.add(second)
    group = PlanningGroup.objects.create(
        name="API FIXED RATE INHERIT GROUP",
        planning_mode=PlanningGroup.FIXED_RATE_SPLIT,
        rate_mode=PlanningGroup.FIXED_RATE,
        min_rate=Decimal("1.70"),
        max_rate=Decimal("1.70"),
        owner_approved=True,
    )
    first_member = PlanningGroupItem.objects.create(
        group=group, canonical_item=first, priority=1, split_percentage=Decimal("50.00"),
        rate_mode=PlanningGroupItem.INHERIT_RATE,
    )
    second_member = PlanningGroupItem.objects.create(
        group=group, canonical_item=second, priority=2, split_percentage=Decimal("50.00"),
        rate_mode=PlanningGroupItem.INHERIT_RATE,
    )
    client, _ = _client(username="planning-group-api-fixed-inherit")

    preview = client.post(
        reverse("license:planning-groups-preview", args=[group.pk]),
        {"total_quantity": "1000.000", "total_cif": "1700.00"},
        format="json",
    )
    payload = {
        "total_quantity": "1000.000",
        "total_cif": "1700.00",
        "preview_fingerprint": preview.json().get("input_fingerprint"),
        "idempotency_key": "fixed-inherit-001",
    }
    first_confirm = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), payload, format="json")
    retry_confirm = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), payload, format="json")

    assert preview.status_code == 200, preview.json()
    by_name = {row["canonical_item_name"]: row for row in preview.json()["allocations"]}
    assert by_name["API FIXED INHERIT FIRST"]["quantity"] == "500.000"
    assert by_name["API FIXED INHERIT FIRST"]["rate"] == "1.70"
    assert by_name["API FIXED INHERIT FIRST"]["cif"] == "850.00"
    assert by_name["API FIXED INHERIT FIRST"]["provenance"]["planning_group_item"] == first_member.pk
    assert by_name["API FIXED INHERIT SECOND"]["quantity"] == "500.000"
    assert by_name["API FIXED INHERIT SECOND"]["rate"] == "1.70"
    assert by_name["API FIXED INHERIT SECOND"]["cif"] == "850.00"
    assert by_name["API FIXED INHERIT SECOND"]["provenance"]["planning_group_item"] == second_member.pk
    assert first_confirm.status_code == 201, first_confirm.json()
    assert retry_confirm.status_code == 200, retry_confirm.json()
    assert retry_confirm.json() == first_confirm.json()
    plans = {plan.item_name.name: plan for plan in LicenseItemPlan.objects.filter(planning_group=group).select_related("item_name")}
    assert len(plans) == 2
    assert plans["API FIXED INHERIT FIRST"].planned_quantity == Decimal("500.000")
    assert plans["API FIXED INHERIT FIRST"].planned_cif_fc == Decimal("850.00")
    assert plans["API FIXED INHERIT FIRST"].unit_price == Decimal("1.70")
    assert plans["API FIXED INHERIT SECOND"].planned_quantity == Decimal("500.000")
    assert plans["API FIXED INHERIT SECOND"].planned_cif_fc == Decimal("850.00")
    assert LicenseItemPlan.objects.filter(planning_group=group).count() == 2


def test_planning_group_api_flexible_rate_split_inherits_group_bounds_allows_below_three_and_rejects_stale_preview():
    product = _item("API FLEXIBLE BELOW THREE")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-FLEX-INHERIT-001")
    import_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=1, description="Flexible Product",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("600.00"), available_value=Decimal("600.00"),
    )
    import_row.items.add(product)
    group = PlanningGroup.objects.create(
        name="API FLEXIBLE RATE INHERIT GROUP",
        planning_mode=PlanningGroup.FLEXIBLE_RATE_SPLIT,
        rate_mode=PlanningGroup.FLEXIBLE_RATE,
        min_rate=Decimal("1.20"),
        max_rate=Decimal("2.00"),
        owner_approved=True,
    )
    member = PlanningGroupItem.objects.create(
        group=group, canonical_item=product, priority=1, split_percentage=Decimal("100.00"),
        rate_mode=PlanningGroupItem.INHERIT_RATE,
    )
    client, _ = _client(username="planning-group-api-flex-inherit")

    preview = client.post(
        reverse("license:planning-groups-preview", args=[group.pk]),
        {"total_quantity": "500.000", "total_cif": "600.00"},
        format="json",
    )
    import_row.debited_quantity = Decimal("10.000")
    import_row.save(update_fields=["debited_quantity"])
    stale = client.post(
        reverse("license:planning-groups-confirm", args=[group.pk]),
        {
            "total_quantity": "500.000",
            "total_cif": "600.00",
            "preview_fingerprint": preview.json().get("input_fingerprint"),
            "idempotency_key": "flex-inherit-stale",
        },
        format="json",
    )
    fresh_fingerprint = _preview_fingerprint(client, group, total_quantity="490.000", total_cif="588.00")
    confirm = client.post(
        reverse("license:planning-groups-confirm", args=[group.pk]),
        {
            "total_quantity": "490.000",
            "total_cif": "588.00",
            "preview_fingerprint": fresh_fingerprint,
            "idempotency_key": "flex-inherit-001",
        },
        format="json",
    )

    assert preview.status_code == 200, preview.json()
    allocation = preview.json()["allocations"][0]
    assert allocation["canonical_item_name"] == "API FLEXIBLE BELOW THREE"
    assert allocation["quantity"] == "500.000"
    assert allocation["rate"] == "1.20"
    assert allocation["cif"] == "600.00"
    assert allocation["provenance"]["planning_group_item"] == member.pk
    assert stale.status_code == 409, stale.json()
    assert stale.json()["code"] == "STALE_PREVIEW"
    assert confirm.status_code == 201, confirm.json()
    plan = LicenseItemPlan.objects.get(planning_group=group)
    assert plan.planned_quantity == Decimal("490.000")
    assert plan.planned_cif_fc == Decimal("588.00")
    assert plan.unit_price == Decimal("1.20")
    assert plan.planning_group_item_id == member.pk
    assert plan.allocation_provenance["planning_mode"] == PlanningGroup.FLEXIBLE_RATE_SPLIT

def test_planning_group_confirm_requires_preview_fingerprint():
    high = _item("API REQUIRE PREVIEW HIGH")
    low = _item("API REQUIRE PREVIEW LOW")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-REQUIRE-PREVIEW-001")
    high_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Require Preview WPC", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    low_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=2, description="Require Preview SWP", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    high_row.items.add(high)
    low_row.items.add(low)
    group = PlanningGroup.objects.create(name="API REQUIRE PREVIEW GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-require-preview")

    response = client.post(
        reverse("license:planning-groups-confirm", args=[group.pk]),
        {"total_quantity": "500.000", "total_cif": "1000.00", "idempotency_key": "require-preview-001"},
        format="json",
    )

    assert response.status_code == 400, response.json()
    assert response.json()["code"] == "PREVIEW_FINGERPRINT_REQUIRED"
    assert LicenseItemPlan.objects.filter(planning_group=group).count() == 0

def test_planning_group_api_confirms_live_preview_into_plan_lines_with_provenance():
    high = _item("API CONFIRM HIGH RATE")
    low = _item("API CONFIRM LOW RATE")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-CONFIRM-001")
    high_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=1, description="Confirm WPC",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"),
    )
    low_row = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=2, description="Confirm SWP",
        quantity=Decimal("500.000"), available_quantity=Decimal("500.000"),
        cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"),
    )
    high_row.items.add(high)
    low_row.items.add(low)
    group = PlanningGroup.objects.create(name="API CONFIRM GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    high_member = PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-confirm")

    response = client.post(
        reverse("license:planning-groups-confirm", args=[group.pk]),
        {"total_quantity": "500.000", "total_cif": "1000.00", "preview_fingerprint": _preview_fingerprint(client, group)},
        format="json",
    )

    assert response.status_code == 201, response.json()
    payload = response.json()
    assert payload["planning_group"] == group.pk
    assert len(payload["plan_lines"]) == 2
    plans = {plan.item_name.name: plan for plan in LicenseItemPlan.objects.filter(planning_group=group).select_related("item_name", "import_item")}
    assert plans["API CONFIRM HIGH RATE"].planned_quantity == Decimal("41.667")
    assert plans["API CONFIRM HIGH RATE"].import_item_id == high_row.pk
    assert plans["API CONFIRM HIGH RATE"].planning_group_item_id == high_member.pk
    assert plans["API CONFIRM HIGH RATE"].allocation_provenance["import_item_id"] == high_row.pk
    assert plans["API CONFIRM LOW RATE"].planned_quantity == Decimal("458.333")


def test_planning_group_confirm_retries_same_idempotency_key_without_duplicate_plan_lines():
    high = _item("API IDEMP HIGH RATE")
    low = _item("API IDEMP LOW RATE")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-IDEMP-001")
    high_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Idemp WPC", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    low_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=2, description="Idemp SWP", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    high_row.items.add(high)
    low_row.items.add(low)
    group = PlanningGroup.objects.create(name="API IDEMP GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-idemp")
    payload = {"total_quantity": "500.000", "total_cif": "1000.00", "preview_fingerprint": _preview_fingerprint(client, group), "idempotency_key": "idem-001"}

    first = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), payload, format="json")
    retry = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), payload, format="json")

    assert first.status_code == 201, first.json()
    assert retry.status_code == 200, retry.json()
    assert retry.json() == first.json()
    assert LicenseItemPlan.objects.filter(planning_group=group).count() == 2


def test_planning_group_confirm_rejects_same_idempotency_key_with_different_payload():
    high = _item("API IDEMP CONFLICT HIGH")
    low = _item("API IDEMP CONFLICT LOW")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-IDEMP-002")
    high_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Conflict WPC", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    low_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=2, description="Conflict SWP", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    high_row.items.add(high)
    low_row.items.add(low)
    group = PlanningGroup.objects.create(name="API IDEMP CONFLICT GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-idemp-conflict")

    first = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), {"total_quantity": "500.000", "total_cif": "1000.00", "preview_fingerprint": _preview_fingerprint(client, group), "idempotency_key": "idem-conflict"}, format="json")
    conflict = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), {"total_quantity": "400.000", "total_cif": "1000.00", "preview_fingerprint": _preview_fingerprint(client, group, total_quantity="400.000"), "idempotency_key": "idem-conflict"}, format="json")

    assert first.status_code == 201, first.json()
    assert conflict.status_code == 409, conflict.json()
    assert conflict.json()["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    assert LicenseItemPlan.objects.filter(planning_group=group).count() == 2


def test_planning_group_confirm_rejects_stale_preview_fingerprint_after_balance_change():
    high = _item("API STALE HIGH")
    low = _item("API STALE LOW")
    license_obj = LicenseDetailsModel.objects.create(license_number="API-STALE-001")
    high_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=1, description="Stale WPC", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    low_row = LicenseImportItemsModel.objects.create(license=license_obj, serial_number=2, description="Stale SWP", quantity=Decimal("500.000"), available_quantity=Decimal("500.000"), cif_fc=Decimal("1000.00"), available_value=Decimal("1000.00"))
    high_row.items.add(high)
    low_row.items.add(low)
    group = PlanningGroup.objects.create(name="API STALE GROUP", planning_mode=PlanningGroup.VALUE_OPTIMIZATION, owner_approved=True)
    PlanningGroupItem.objects.create(group=group, canonical_item=high, priority=1, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("13.00"))
    PlanningGroupItem.objects.create(group=group, canonical_item=low, priority=2, rate_mode=PlanningGroupItem.FIXED_RATE, rate=Decimal("1.00"))
    client, _ = _client(username="planning-group-api-stale")

    preview = client.post(reverse("license:planning-groups-preview", args=[group.pk]), {"total_quantity": "500.000", "total_cif": "1000.00"}, format="json")
    high_row.debited_quantity = Decimal("10.000")
    high_row.save(update_fields=["debited_quantity"])
    confirm = client.post(reverse("license:planning-groups-confirm", args=[group.pk]), {"total_quantity": "500.000", "total_cif": "1000.00", "preview_fingerprint": preview.json()["input_fingerprint"], "idempotency_key": "stale-001"}, format="json")

    assert preview.status_code == 200, preview.json()
    assert confirm.status_code == 409, confirm.json()
    assert confirm.json()["code"] == "STALE_PREVIEW"
    assert "input_fingerprint" in confirm.json()["current"]
    assert LicenseItemPlan.objects.filter(planning_group=group).count() == 0
