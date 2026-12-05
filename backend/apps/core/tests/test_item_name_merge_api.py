from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.core.models import CompanyModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.models.planning import SionPlanningRule, SionPlanningUnitValueRow


pytestmark = pytest.mark.django_db
URL = "/api/masters/item-names/"


@pytest.fixture
def manager_client(settings):
    settings.MDS_ENABLED = False
    user = get_user_model().objects.create_user(username="item-merge-manager", password="x")
    user.groups.add(Group.objects.get_or_create(name="USER_MANAGER")[0])
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def reader_client(settings):
    settings.MDS_ENABLED = False
    user = get_user_model().objects.create_user(username="item-merge-reader", password="x")
    user.groups.add(Group.objects.get_or_create(name="LICENSE_VIEWER")[0])
    client = APIClient()
    client.force_authenticate(user)
    return client


def _world():
    company = CompanyModel.objects.create(name="Merge Importer", iec="MERGE001")
    licence = LicenseDetailsModel.objects.create(
        license_number="ITEM-MERGE-API", license_date=date.today(), license_expiry_date=date.today(),
        exporter=company,
    )
    source = ItemNameModel.objects.create(name="Source Merge Item")
    target = ItemNameModel.objects.create(name="Target Merge Item")
    import_item = LicenseImportItemsModel.objects.create(
        license=licence, serial_number=1, description="Merge source", quantity=Decimal("10.000"),
        cif_fc=Decimal("100.00"),
    )
    import_item.items.add(source)
    plan = LicenseItemPlan.objects.create(
        license=licence, import_item=import_item, item_name=source, planned_quantity=Decimal("3.000"),
        planned_cif_fc=Decimal("30.00"),
    )
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="MERGE-BOE", bill_of_entry_date=date.today(),
        exchange_rate=Decimal("82.00"), product_name="Merge source",
        planning_target_item=source,
    )
    row = RowDetails.objects.create(bill_of_entry=boe, sr_number=import_item, transaction_type=DEBIT, qty=Decimal("2.000"))
    allotment = AllotmentModel.objects.create(company=company, item_name="Merge source", planning_target_item=source)
    allotment_item = AllotmentItems.objects.create(
        allotment=allotment, item=import_item, qty=Decimal("1.000"),
        cif_fc=Decimal("10.00"), planning_target_item=source,
    )
    return {
        "source": source, "target": target, "import_item": import_item, "plan": plan,
        "boe": boe, "row": row, "allotment": allotment, "allotment_item": allotment_item,
    }


def _planning_rule():
    head = HeadSIONNormsModel.objects.create(name="Merge API SION Head")
    norm = SionNormClassModel.objects.create(
        head_norm=head, norm_class="MERGE-API", description="Merge API norm",
    )
    return SionPlanningRule.objects.create(
        sion=norm, name="Merge API unit value", max_unit_price=Decimal("100.00"),
        unit="KGS", priority=1, strategy="SPLIT_BY_UNIT_VALUE",
    )


def test_item_name_merge_api_repoints_dependencies_and_deletes_source(manager_client):
    w = _world()

    response = manager_client.post(
        f"{URL}{w['source'].pk}/merge/",
        {"target_item_name_id": w["target"].pk, "confirm": True},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["success"] is True
    assert response.data["source"] == {"id": w["source"].pk, "name": "Source Merge Item"}
    assert response.data["target"] == {"id": w["target"].pk, "name": "Target Merge Item"}
    assert response.data["models"]["licence_import_items"]["migrated"] == 1
    assert response.data["models"]["licence_import_items"]["skipped_existing"] == 0
    assert response.data["models"]["boe_items"]["migrated"] == 1
    assert response.data["models"]["boe_items"]["skipped_existing"] == 0
    assert response.data["models"]["allotment_items"]["migrated"] == 2
    assert response.data["models"]["allotment_items"]["skipped_existing"] == 0
    assert response.data["summary"]["relationships_migrated"] >= 4
    assert response.data["source_deleted"] is True
    assert not ItemNameModel.objects.filter(pk=w["source"].pk).exists()
    assert list(w["import_item"].items.values_list("pk", flat=True)) == [w["target"].pk]
    w["plan"].refresh_from_db()
    w["boe"].refresh_from_db()
    w["allotment"].refresh_from_db()
    w["allotment_item"].refresh_from_db()
    assert w["plan"].item_name_id == w["target"].pk
    assert w["boe"].planning_target_item_id == w["target"].pk
    assert w["allotment"].planning_target_item_id == w["target"].pk
    assert w["allotment_item"].planning_target_item_id == w["target"].pk
    assert w["import_item"].quantity == Decimal("10.000") and w["import_item"].cif_fc == Decimal("100.00")


def test_item_name_merge_with_no_dependencies_deletes_source(manager_client):
    source = ItemNameModel.objects.create(name="Unused Source")
    target = ItemNameModel.objects.create(name="Unused Target")

    response = manager_client.post(
        f"{URL}{source.pk}/merge/",
        {"target_item_name_id": target.pk, "confirm": True},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["summary"]["records_migrated"] == 0
    assert response.data["summary"]["records_skipped_existing"] == 0
    assert response.data["summary"]["unique_constraint_conflicts_resolved"] == 0
    assert response.data["summary"]["records_requiring_manual_resolution"] == 0
    assert not ItemNameModel.objects.filter(pk=source.pk).exists()


def test_item_name_merge_skips_duplicate_import_item_relationship(manager_client):
    w = _world()
    w["import_item"].items.add(w["target"])

    response = manager_client.post(
        f"{URL}{w['source'].pk}/merge/",
        {"target_item_name_id": w["target"].pk, "confirm": True},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["models"]["licence_import_items"]["migrated"] == 0
    assert response.data["models"]["licence_import_items"]["skipped_existing"] == 1
    assert not ItemNameModel.objects.filter(pk=w["source"].pk).exists()
    assert list(w["import_item"].items.values_list("pk", flat=True)) == [w["target"].pk]


def test_item_name_merge_skips_equivalent_unit_value_duplicate(manager_client):
    source = ItemNameModel.objects.create(name="Unit Value Source")
    target = ItemNameModel.objects.create(name="Unit Value Target")
    rule = _planning_rule()
    SionPlanningUnitValueRow.objects.create(
        rule=rule, import_item=target, min_unit_price=Decimal("10.00"),
        max_unit_price=Decimal("20.00"), preferred_unit_price=Decimal("15.00"),
        cif_restriction_percentage=Decimal("5.00"), priority=2,
    )
    source_row = SionPlanningUnitValueRow.objects.create(
        rule=rule, import_item=source, min_unit_price=Decimal("10.00"),
        max_unit_price=Decimal("20.00"), preferred_unit_price=Decimal("15.00"),
        cif_restriction_percentage=Decimal("5.00"), priority=2,
    )

    response = manager_client.post(
        f"{URL}{source.pk}/merge/",
        {"target_item_name_id": target.pk, "confirm": True},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["models"]["other_relationships"]["migrated"] == 0
    assert response.data["models"]["other_relationships"]["skipped_existing"] == 1
    assert response.data["summary"]["unique_constraint_conflicts_resolved"] == 1
    assert response.data["constraint_details"] == [{
        "constraint": "uniq_unit_value_row_per_item",
        "model": "SionPlanningUnitValueRow",
        "action": "target_sion_unit_value_retained",
    }]
    assert not ItemNameModel.objects.filter(pk=source.pk).exists()
    assert not SionPlanningUnitValueRow.objects.filter(pk=source_row.pk).exists()
    assert list(SionPlanningUnitValueRow.objects.values_list("rule_id", "import_item_id")) == [(rule.pk, target.pk)]


def test_item_name_merge_target_unit_value_takes_priority_when_prices_differ(manager_client):
    source = ItemNameModel.objects.create(name="Unit Value Conflict Source")
    target = ItemNameModel.objects.create(name="Unit Value Conflict Target")
    rule = _planning_rule()
    target_row = SionPlanningUnitValueRow.objects.create(
        rule=rule, import_item=target, min_unit_price=Decimal("10.00"),
        max_unit_price=Decimal("20.00"), preferred_unit_price=Decimal("15.00"),
        cif_restriction_percentage=Decimal("5.00"), priority=2,
    )
    source_row = SionPlanningUnitValueRow.objects.create(
        rule=rule, import_item=source, min_unit_price=Decimal("11.00"),
        max_unit_price=Decimal("20.00"), preferred_unit_price=Decimal("15.00"),
        cif_restriction_percentage=Decimal("5.00"), priority=2,
    )

    response = manager_client.post(
        f"{URL}{source.pk}/merge/",
        {"target_item_name_id": target.pk, "confirm": True},
        format="json",
    )

    assert response.status_code == 200, response.data
    target_row.refresh_from_db()
    assert target_row.import_item_id == target.pk
    assert target_row.min_unit_price == Decimal("10.00")
    assert target_row.max_unit_price == Decimal("20.00")
    assert target_row.preferred_unit_price == Decimal("15.00")
    assert not SionPlanningUnitValueRow.objects.filter(pk=source_row.pk).exists()
    assert not ItemNameModel.objects.filter(pk=source.pk).exists()
    assert response.data["summary"]["records_skipped_existing"] == 1
    assert response.data["summary"]["unique_constraint_conflicts_resolved"] == 1
    assert response.data["constraint_details"] == [{
        "constraint": "uniq_unit_value_row_per_item",
        "model": "SionPlanningUnitValueRow",
        "action": "target_sion_unit_value_retained",
    }]


def test_item_name_merge_validation_and_permissions(manager_client, reader_client):
    source = ItemNameModel.objects.create(name="Validation Source")
    target = ItemNameModel.objects.create(name="Validation Target")

    same = manager_client.post(f"{URL}{source.pk}/merge/", {"target_item_name_id": source.pk, "confirm": True}, format="json")
    assert same.status_code == 400 and "itself" in same.data["detail"]

    missing = manager_client.post(f"{URL}{source.pk}/merge/", {"target_item_name_id": 999999, "confirm": True}, format="json")
    assert missing.status_code == 400 and "target_item_name_id" in missing.data

    unconfirmed = manager_client.post(f"{URL}{source.pk}/merge/", {"target_item_name_id": target.pk}, format="json")
    assert unconfirmed.status_code == 400 and "confirm" in unconfirmed.data

    forbidden = reader_client.post(f"{URL}{source.pk}/merge/", {"target_item_name_id": target.pk, "confirm": True}, format="json")
    assert forbidden.status_code == 403


def test_item_name_direct_delete_is_rejected_for_canonical_items(manager_client):
    source = ItemNameModel.objects.create(name="Direct Delete Source")

    response = manager_client.delete(f"{URL}{source.pk}/")

    assert response.status_code == 400
    assert response.data["detail"] == "Use the Item Name merge workflow to delete a canonical Item Name."
    assert ItemNameModel.objects.filter(pk=source.pk).exists()
