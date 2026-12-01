"""
Regression tests for `LicenseItemPlanViewSet.bulk_upsert`'s per-group capacity
check (`apps/license/views/item_plan.py`) after `plan_grouping.plan_group_key`
became HSN-aware (HSN + normalized description, not description alone).

Real-world case: license 0311009149 has three import items sharing the
description "RELEVANT TARTARIC ACID (FOOD GRADE RELEVANT )" split across two
HSNs (29181400: qty 9458.810; 29181200 x2: qty 153.000 + 549.110). Under the
OLD description-only grouping all three pooled into one capacity (10160.920),
and a real saved plan used exactly that pooled total on the representative
item. Under the NEW HSN-aware grouping, the 29181400 item is its own group
with its own capacity (9458.810 only) — the same save must now be rejected,
and a correctly-split save (one line per HSN sub-group) must succeed.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan,
)

User = get_user_model()

BULK_UPSERT_URL = "/api/license-item-plans/bulk-upsert/"


@pytest.fixture
def license_manager_client(db, tartaric_acid_license):
    license_obj = tartaric_acid_license[0]
    user = User.objects.create_user(
        username="item-plan-manager",
        email="item-plan-manager@example.com",
        password="RoleP@ssw0rd123",
    )
    group, _ = Group.objects.get_or_create(name="LICENSE_MANAGER")
    user.groups.add(group)
    token = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return client


def _hs(code):
    obj, _ = HSCodeModel.objects.get_or_create(hs_code=code)
    return obj


@pytest.fixture
def tartaric_acid_license(db):
    company = CompanyModel.objects.create(iec="5234567890", name="Tartaric Acid Exporter")
    license_obj = LicenseDetailsModel.objects.create(
        license_number="0311009149-TEST",
        license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=30),
        exporter=company,
    )
    LicenseExportItemModel.objects.create(license=license_obj, cif_fc=Decimal("50000.00"))
    desc = "RELEVANT TARTARIC ACID (FOOD GRADE RELEVANT )"
    item_29181400 = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=4, description=desc,
        hs_code=_hs("29181400"),
        quantity=Decimal("9458.810"), available_quantity=Decimal("9458.810"),
    )
    item_29181200_a = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=14, description=desc,
        hs_code=_hs("29181200"),
        quantity=Decimal("153.000"), available_quantity=Decimal("153.000"),
    )
    item_29181200_b = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=24, description=desc,
        hs_code=_hs("29181200"),
        quantity=Decimal("549.110"), available_quantity=Decimal("549.110"),
    )
    return license_obj, item_29181400, item_29181200_a, item_29181200_b


@pytest.mark.django_db
def test_pooling_two_different_hsn_items_under_one_plan_line_is_capped_to_its_hsn_group(
    license_manager_client, tartaric_acid_license,
):
    # This reproduces the OLD (description-only) behaviour that let a single
    # plan line on one item (HSN 29181400, capacity 9458.810) absorb the
    # total pooled across BOTH HSNs (10160.920). HSN grouping must prevent that:
    # the valid 29181400 portion is saved and the exact unavailable portion is
    # returned as a shortage rather than abandoning the rest of the plan.
    license_obj, item_29181400, item_a, item_b = tartaric_acid_license

    resp = license_manager_client.post(BULK_UPSERT_URL, {
        "license": license_obj.id,
        "lines": [{
            "import_item": item_29181400.id,
            "item_name": None,
            "planned_quantity": "10160.920",
            "unit_price": "1.50",
            "planned_cif_fc": "15241.38",
            "note": "",
        }],
    }, format="json")

    assert resp.status_code == 200, resp.data
    assert resp.data["saved"] == 1
    (line,) = resp.data["lines"]
    assert Decimal(str(line["planned_quantity"])) == Decimal("9458.810")
    assert Decimal(str(line["requested_planned_qty"])) == Decimal("10160.920")
    assert Decimal(str(line["effective_planned_qty"])) == Decimal("9458.810")
    assert Decimal(str(line["capped_qty"])) == Decimal("702.110")
    assert line["was_quantity_capped"] is True


@pytest.mark.django_db
def test_correctly_split_plan_across_hsn_groups_is_accepted(
    license_manager_client, tartaric_acid_license,
):
    license_obj, item_29181400, item_a, item_b = tartaric_acid_license

    resp = license_manager_client.post(BULK_UPSERT_URL, {
        "license": license_obj.id,
        "lines": [
            {
                "import_item": item_29181400.id, "item_name": None,
                "planned_quantity": "9458.810", "unit_price": "1.50",
                "planned_cif_fc": "14188.22", "note": "",
            },
            {
                "import_item": item_a.id, "item_name": None,
                "planned_quantity": "702.110", "unit_price": "1.50",
                "planned_cif_fc": "1053.17", "note": "",
            },
        ],
    }, format="json")

    assert resp.status_code == 200, resp.data
    assert resp.data["saved"] == 2
    assert LicenseItemPlan.objects.filter(license=license_obj).count() == 2


@pytest.mark.django_db
def test_pooling_within_the_same_hsn_subgroup_still_works(
    license_manager_client, tartaric_acid_license,
):
    # item_a and item_b are the SAME HSN (29181200) and description — they
    # remain one pooled group (153.000 + 549.110 = 702.110 capacity), same
    # as before this change.
    license_obj, item_29181400, item_a, item_b = tartaric_acid_license

    resp = license_manager_client.post(BULK_UPSERT_URL, {
        "license": license_obj.id,
        "lines": [{
            "import_item": item_a.id, "item_name": None,
            "planned_quantity": "702.110", "unit_price": "1.50",
            "planned_cif_fc": "1053.17", "note": "",
        }],
    }, format="json")

    assert resp.status_code == 200, resp.data


@pytest.mark.django_db
def test_grouped_children_reuse_saved_lines_and_share_the_exact_parent_entitlement(
    license_manager_client, tartaric_acid_license,
):
    from apps.license.services.plan_utilization import plan_utilization_rows

    licence, standalone, source, sibling = tartaric_acid_license
    parent = ItemNameModel.objects.create(name="Tartaric group")
    first = ItemNameModel.objects.create(name="Tartaric first product", parent=parent)
    second = ItemNameModel.objects.create(name="Tartaric second product", parent=parent)
    inactive = ItemNameModel.objects.create(name="Discontinued product", parent=parent, is_active=False)
    source.items.add(parent)
    saved = LicenseItemPlan.objects.create(
        import_item=source, item_name=first, planned_quantity=Decimal("70"),
        unit_price=Decimal("2"), planned_cif_fc=Decimal("140"), note="Keep this decision",
        planning_rule_priority=7,
    )
    unrelated = LicenseItemPlan.objects.create(
        import_item=standalone, planned_quantity=Decimal("20"), planned_cif_fc=Decimal("40"),
    )

    rows = {row["group_id"]: row for row in plan_utilization_rows(licence)}
    assert "configured_item_groups" not in rows[standalone.pk]
    (source_group,) = rows[source.pk]["configured_item_groups"]
    assert source_group["import_item_id"] == source.pk
    assert source_group["parent_item_name_id"] == parent.pk
    assert Decimal(source_group["entitlement_quantity"]) == Decimal("153")
    assert [child["id"] for child in source_group["children"]] == [first.pk, second.pk]
    assert sibling.pk in rows[source.pk]["member_ids"]

    payload = {
        "license": licence.pk,
        "planning_group": source.pk,
        "lines": [{
            "import_item": source.pk, "item_name": second.pk,
            "planned_quantity": "100", "unit_price": "2",
        }],
    }
    response = license_manager_client.post(BULK_UPSERT_URL, payload, format="json")
    assert response.status_code == 200, response.data
    assert Decimal(str(response.data["lines"][0]["capped_qty"])) == Decimal("17")
    second_plan = LicenseItemPlan.objects.get(import_item=source, item_name=second)
    assert second_plan.planned_quantity == Decimal("83")

    payload["lines"][0]["planned_quantity"] = "80"
    response = license_manager_client.post(BULK_UPSERT_URL, payload, format="json")
    assert response.status_code == 200, response.data
    second_plan.refresh_from_db()
    assert second_plan.planned_quantity == Decimal("80")
    assert LicenseItemPlan.objects.filter(import_item=source).count() == 2
    saved.refresh_from_db()
    unrelated.refresh_from_db()
    assert saved.planned_quantity == Decimal("70")
    assert saved.planning_rule_priority == 7
    assert saved.note == "Keep this decision"
    assert unrelated.planned_quantity == Decimal("20")

    payload["lines"][0]["item_name"] = inactive.pk
    response = license_manager_client.post(BULK_UPSERT_URL, payload, format="json")
    assert response.status_code == 400
    assert not LicenseItemPlan.objects.filter(import_item=source, item_name=inactive).exists()


    # A legacy caller without the additive scope can still submit multiple
    # standalone sources on a licence that also has a configured Item Name.
    response = license_manager_client.post(BULK_UPSERT_URL, {
        "license": licence.pk,
        "lines": [
            {"import_item": standalone.pk, "planned_quantity": "25", "unit_price": "2"},
            {"import_item": sibling.pk, "planned_quantity": "4", "unit_price": "2"},
        ],
    }, format="json")
    assert response.status_code == 200, response.data
    unrelated.refresh_from_db()
    second_plan.refresh_from_db()
    assert unrelated.planned_quantity == Decimal("25")
    assert second_plan.planned_quantity == Decimal("80")


@pytest.mark.django_db
def test_norm_planning_expands_only_current_membership_and_stores_exact_links(
    license_manager_client, tartaric_acid_license,
):
    from apps.core.models import (
        HeadSIONNormsModel, ItemNameChildMembership, ItemNameNormMembership, SionNormClassModel,
    )
    from apps.license.services.plan_utilization import plan_utilization_rows

    licence, standalone, source, sibling = tartaric_acid_license
    parent = ItemNameModel.objects.create(name="Confirmed norm parent")
    legacy = ItemNameModel.objects.create(name="Legacy global child", parent=parent)
    shared = ItemNameModel.objects.create(name="Shared norm product")
    norm_product = ItemNameModel.objects.create(name="Current norm product")
    retired_product = ItemNameModel.objects.create(name="Retired product")
    head = HeadSIONNormsModel.objects.create(name="Scoped merchandise")
    first_norm = SionNormClassModel.objects.create(head_norm=head, norm_class="ENP1", is_active=True)
    second_norm = SionNormClassModel.objects.create(head_norm=head, norm_class="ENP2", is_active=True)
    first_parent = ItemNameNormMembership.objects.create(norm=first_norm, parent=parent)
    second_parent = ItemNameNormMembership.objects.create(norm=second_norm, parent=parent)
    shared_first = ItemNameChildMembership.objects.create(norm_parent=first_parent, product=shared)
    shared_second = ItemNameChildMembership.objects.create(norm_parent=second_parent, product=shared)
    current = ItemNameChildMembership.objects.create(norm_parent=second_parent, product=norm_product)
    ItemNameChildMembership.objects.create(norm_parent=second_parent, product=retired_product, is_active=False)

    LicenseImportItemsModel.objects.filter(pk=source.pk).update(confirmed_norm_parent=second_parent)
    source.items.add(parent)
    existing = LicenseItemPlan.objects.create(
        import_item=source, item_name=shared, planned_quantity=Decimal("20"),
        unit_price=Decimal("3"), planned_cif_fc=Decimal("60"), planning_rule_priority=7,
    )
    (row,) = [row for row in plan_utilization_rows(licence) if row["group_id"] == source.pk]
    (configured,) = row["configured_item_groups"]
    assert configured["norm_parent_id"] == second_parent.pk
    assert configured["norm_code"] == "ENP2"
    assert {child["id"]: child["child_membership_id"] for child in configured["children"]} == {
        shared.pk: shared_second.pk, norm_product.pk: current.pk,
    }
    assert not LicenseItemPlan.objects.filter(item_name__in=[legacy, norm_product, retired_product]).exists()

    lines = [
        {
            "import_item": source.pk, "item_name": norm_product.pk, "child_membership_id": current.pk,
            "planned_quantity": "45", "unit_price": "2",
        },
        {
            "import_item": source.pk, "item_name": shared.pk, "child_membership_id": shared_first.pk,
            "planned_quantity": "35", "unit_price": "3",
        },
    ]
    payload = {"license": licence.pk, "planning_group": source.pk, "lines": lines}
    rejected = license_manager_client.post(BULK_UPSERT_URL, payload, format="json")
    assert rejected.status_code == 400, rejected.data
    assert not LicenseItemPlan.objects.filter(item_name=norm_product).exists()

    lines[1]["child_membership_id"] = shared_second.pk
    response = license_manager_client.post(BULK_UPSERT_URL, payload, format="json")
    assert response.status_code == 200, response.data
    new_plan = LicenseItemPlan.objects.get(import_item=source, item_name=norm_product)
    assert new_plan.norm_parent_id == second_parent.pk
    assert new_plan.child_membership_id == current.pk
    existing.refresh_from_db()
    assert existing.norm_parent_id == second_parent.pk
    assert existing.child_membership_id == shared_second.pk
    assert existing.planning_rule_priority == 7
    assert existing.planned_quantity == Decimal("35")

    response = license_manager_client.post(BULK_UPSERT_URL, payload, format="json")
    assert response.status_code == 200, response.data
    assert LicenseItemPlan.objects.filter(import_item=source).count() == 2


    auto = license_manager_client.post(f"/api/licenses/{licence.pk}/auto-plan/", {}, format="json")
    assert auto.status_code == 409, auto.data
    assert auto.data["code"] == "MANUAL_NORM_PLANNING_REQUIRED"

    from apps.license.services.canonical_planning_service import CanonicalPlanningService, ManualNormPlanningRequired

    with pytest.raises(ManualNormPlanningRequired):
        CanonicalPlanningService.build_canonical_plan(
            license_id=licence.pk, force_replan=True,
            items=[{"import_item": source.pk, "item_name": shared.pk, "planned_quantity": "10"}],
        )
    existing.refresh_from_db()
    assert existing.planned_quantity == Decimal("35")
    assert existing.planning_rule_priority == 7


    from apps.allotment.models import AllotmentItems, AllotmentModel
    from apps.license.services.planning_usage_reconciliation import aggregate_license_usage, reconcile_license_plans

    allotment = AllotmentModel.objects.create(company=licence.exporter, type="AT")
    AllotmentItems.objects.create(
        allotment=allotment, item=source, planning_target_item=norm_product, child_membership=current,
        allocation_basis="PLAN", qty=Decimal("50"), cif_fc=Decimal("100"),
    )

    usage = aggregate_license_usage(licence.pk)
    assert usage["mapped"][source.pk, norm_product.pk]["unlinked_allotment_quantity"] == Decimal("50")
    assert usage["scoped_mapped"][source.pk, current.pk]["unlinked_allotment_quantity"] == Decimal("50")
    plans = reconcile_license_plans(licence.pk)["plans"]
    assert plans[new_plan.pk]["reconciled_planned_quantity"] == Decimal("45")
    assert plans[new_plan.pk]["excess_quantity"] == Decimal("5")
    assert plans[new_plan.pk]["reconciliation_status"] == "MANUAL_PLANNING_REQUIRED"
    assert plans[existing.pk]["reconciled_planned_quantity"] == Decimal("35")
    assert plans[existing.pk]["effective_used_quantity"] == Decimal("0")


    source.items.add(retired_product)
    (row,) = [row for row in plan_utilization_rows(licence) if row["group_id"] == source.pk]
    assert "configured_item_groups" not in row
    rejected = license_manager_client.post(BULK_UPSERT_URL, {
        "license": licence.pk,
        "planning_group": source.pk,
        "lines": [{"import_item": source.pk, "item_name": retired_product.pk, "planned_quantity": "10"}],
    }, format="json")
    assert rejected.status_code == 400, rejected.data
    existing.refresh_from_db()
    assert existing.planned_quantity == Decimal("35")
