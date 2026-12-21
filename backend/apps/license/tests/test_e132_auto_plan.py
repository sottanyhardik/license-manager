"""E132 generic execution contracts (60/40 target rules are database data)."""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.core.models import (
    CompanyModel, HSCodeModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel,
)
from apps.license.api.views.item_pivot_report import ItemPivotReportView
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel,
    LicenseItemPlan, LicenseReplanRequest, SionPlanningPercentageRow, SionPlanningRule,
)
from apps.license.services.license_overview_summary import get_overview_counts
from apps.license.services.planning_usage_reconciliation import (
    aggregate_license_usage, reconcile_license_plans,
)
from apps.license.services.sion_product_classifier import CanonicalInput, SionProductClassifier
from apps.license.tests.planning_contract_support import compute, rule


def test_e132_aliases_resolve_before_persisted_target_mapping():
    assert SionProductClassifier.resolve_canonical_input("palm kernel oil") is CanonicalInput.PKO
    assert SionProductClassifier.resolve_canonical_input("cheese") is CanonicalInput.CHEESE


def test_e132_generic_rules_keep_other_valid_rows_after_shortage(monkeypatch):
    result = compute(monkeypatch, rules=[
        rule(key="pko", output="PKO", price="2", priority=1),
        rule(key="cheese", output="CHEESE", price="3", priority=2),
    ], records=[
        {"record_id": "p", "item_key": "pko", "quantity": 40, "available_quantity": 40},
        {"record_id": "c", "item_key": "cheese", "quantity": 40, "available_quantity": 40},
    ], balance_cif="100")
    assert [(line.output_key, line.quantity) for line in result.rows] == [
        ("PKO", Decimal("40")), ("CHEESE", Decimal("20") / Decimal("3")),
    ]
    assert result.remaining_cif == Decimal("0")


@pytest.mark.django_db
def test_newly_imported_e132_license_is_auto_planned_by_durable_worker(
    django_capture_on_commit_callbacks,
):
    head = HeadSIONNormsModel.objects.create(name="E132 auto plan")
    sion = SionNormClassModel.objects.create(
        head_norm=head, norm_class="E132", is_active=True,
    )
    apple_target = ItemNameModel.objects.create(
        name="APPLE DICES - E132", sion_norm_class=sion,
    )
    pko_target = ItemNameModel.objects.create(
        name="PKO - E132", sion_norm_class=sion,
    )
    cheese_target = ItemNameModel.objects.create(
        name="CHEESE CREAM BUTTER AND FATS - E132", sion_norm_class=sion,
    )
    apple_rule = SionPlanningRule.objects.create(
        sion=sion,
        name="APPLE DICES",
        import_item=apple_target,
        strategy="STANDARD",
        priority=1,
        max_unit_price=Decimal("13.00"),
        unit="KG",
        is_active=True,
        expression={"operator": "AND", "conditions": [
            {"operator": "OR", "conditions": [
                {"field": "HSN", "comparator": "STARTS_WITH", "value": "0813"},
                {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "0813"},
                {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "fruit"},
            ]},
        ]},
    )
    split_rule = SionPlanningRule.objects.create(
        sion=sion,
        name="VEG OIL",
        strategy="SPLIT_BY_PERCENT",
        priority=2,
        max_unit_price=Decimal("7.00"),
        unit="KG",
        is_active=True,
        expression={"operator": "AND", "conditions": [
            {"operator": "OR", "conditions": [
                {"field": "HSN", "comparator": "STARTS_WITH", "value": "0406"},
                {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "0406"},
            ]},
            {"operator": "OR", "conditions": [
                {"field": "HSN", "comparator": "STARTS_WITH", "value": "1513"},
                {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "1513"},
            ]},
            {"field": "PRODUCT_DESCRIPTION", "comparator": "NOT_CONTAINS", "value": "CHEESE"},
        ]},
    )
    SionPlanningPercentageRow.objects.create(
        rule=split_rule, import_item=pko_target, percentage=Decimal("40.00"),
        unit_price=Decimal("1.80"), priority=1,
    )
    SionPlanningPercentageRow.objects.create(
        rule=split_rule, import_item=cheese_target, percentage=Decimal("60.00"),
        unit_price=Decimal("5.50"), priority=2,
    )
    apple_hs = HSCodeModel.objects.create(
        hs_code="081340", product_description="Dried fruit", unit="KG",
    )
    oil_hs = HSCodeModel.objects.create(
        hs_code="15132900", product_description="Vegetable oil", unit="KG",
    )
    company = CompanyModel.objects.create(iec="E132AUTO01", name="E132 New Import Co")
    license_obj = LicenseDetailsModel.objects.create(
        exporter=company,
        license_number="E132-NEW-IMPORT-001",
        license_date=date.today(),
        license_expiry_date=date.today() + timedelta(days=30),
    )
    LicenseExportItemModel.objects.create(
        license=license_obj, norm_class=sion, cif_fc=Decimal("1000.00"),
    )

    with patch("apps.license.tasks.dispatch_replan_requests.delay") as dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            apple_import = LicenseImportItemsModel.objects.create(
                license=license_obj, serial_number=1, hs_code=apple_hs,
                description="Apple Dices Fruit", unit="KG",
                quantity=Decimal("10.000"), available_quantity=Decimal("10.000"),
                cif_fc=Decimal("100.00"),
            )
            split_import = LicenseImportItemsModel.objects.create(
                license=license_obj, serial_number=2, hs_code=oil_hs,
                description="Vegetable Oil Dairy 0406", unit="KG",
                quantity=Decimal("100.000"), available_quantity=Decimal("100.000"),
                cif_fc=Decimal("900.00"),
            )

    request = LicenseReplanRequest.objects.get(license=license_obj)
    assert request.status == LicenseReplanRequest.STATUS_PENDING
    assert request.reason == "import_item_changed"
    assert not LicenseItemPlan.objects.filter(license=license_obj).exists()
    assert dispatch.call_args_list

    from apps.license.tasks import dispatch_replan_requests, replan_license_task
    with patch("apps.license.tasks.replan_license_task.apply_async") as apply_async:
        apply_async.return_value.id = "e132-new-import-task"
        assert dispatch_replan_requests.run([request.pk]) == {"dispatched": 1}
    request.refresh_from_db()
    assert request.status == LicenseReplanRequest.STATUS_QUEUED

    result = replan_license_task.run(request.pk)

    assert result["status"] == LicenseReplanRequest.STATUS_SUCCEEDED, result
    request.refresh_from_db()
    license_obj.refresh_from_db()
    assert request.status == LicenseReplanRequest.STATUS_SUCCEEDED
    assert request.planned_revision == request.source_revision
    assert request.source_revision == license_obj.planning_source_revision
    assert license_obj.planning_applied_revision == license_obj.planning_source_revision

    plans = list(
        LicenseItemPlan.objects.filter(license=license_obj)
        .select_related("item_name", "import_item", "planning_rule")
        .order_by("id")
    )
    assert [
        (
            plan.import_item_id,
            plan.item_name_id,
            plan.planned_quantity,
            plan.unit_price,
            plan.planned_cif_fc,
            plan.planning_rule_id,
            plan.allocation_provenance["strategy"],
        )
        for plan in plans
    ] == [
        (
            apple_import.pk, apple_target.pk, Decimal("10.000"), Decimal("13.00"),
            Decimal("130.00"), apple_rule.pk, "STANDARD",
        ),
        (
            split_import.pk, pko_target.pk, Decimal("40.000"), Decimal("1.80"),
            Decimal("72.00"), split_rule.pk, "SPLIT_BY_PERCENT",
        ),
        (
            split_import.pk, cheese_target.pk, Decimal("60.000"), Decimal("5.50"),
            Decimal("330.00"), split_rule.pk, "SPLIT_BY_PERCENT",
        ),
    ]
    assert plans[1].allocation_provenance["source_item_ids"] == [split_import.pk]
    assert plans[2].allocation_provenance["source_item_ids"] == [split_import.pk]

    boe = BillOfEntryModel.objects.create(
        company=company,
        bill_of_entry_number="E132-AUTO-BOE-1",
        bill_of_entry_date=date(2026, 1, 5),
        exchange_rate=Decimal("80"),
        product_name="Palm kernel oil",
    )
    BillOfEntryModel.objects.filter(pk=boe.pk).update(
        planning_target_item=pko_target,
        planning_mapping_status="MAPPED_EXPLICIT",
    )
    RowDetails.objects.create(
        bill_of_entry=boe,
        sr_number=split_import,
        transaction_type=DEBIT,
        qty=Decimal("10.000"),
        cif_fc=Decimal("18.00"),
        cif_inr=Decimal("1440.00"),
    )
    allotment = AllotmentModel.objects.create(
        company=company,
        item_name="E132 AUTO ALLOTMENT",
        required_quantity=Decimal("5.000"),
        invoice="E132-AUTO-ALLOT-1",
    )
    AllotmentModel.objects.filter(pk=allotment.pk).update(
        planning_target_item=pko_target,
        planning_mapping_status="MAPPED_EXPLICIT",
    )
    AllotmentItems.objects.create(
        allotment=allotment,
        item=split_import,
        qty=Decimal("5.000"),
        cif_fc=Decimal("9.00"),
        cif_inr=Decimal("720.00"),
        planning_target_item=pko_target,
    )

    usage = aggregate_license_usage(license_obj.pk)
    assert usage["unmapped_usage"] == []
    assert usage["mapped"][(split_import.pk, pko_target.pk)] == {
        "boe_used_quantity": Decimal("10.000"),
        "boe_used_cif": Decimal("18.00"),
        "unlinked_allotment_quantity": Decimal("5.000"),
        "unlinked_allotment_cif": Decimal("9.00"),
    }

    reconciliation = reconcile_license_plans(license_obj.pk)
    pko_position = reconciliation["plans"][plans[1].pk]
    assert pko_position["effective_used_quantity"] == Decimal("15.000")
    assert pko_position["effective_used_cif"] == Decimal("27.00")
    assert pko_position["reconciled_planned_quantity"] == Decimal("40.000")
    assert pko_position["reconciled_planned_cif"] == Decimal("72.00")
    assert pko_position["remaining_quantity"] == Decimal("0.000")
    assert pko_position["remaining_cif"] == Decimal("0.00")
    cheese_position = reconciliation["plans"][plans[2].pk]
    assert cheese_position["effective_used_quantity"] == Decimal("0.000")
    assert cheese_position["reconciled_planned_quantity"] == Decimal("60.000")
    assert cheese_position["reconciled_planned_cif"] == Decimal("330.00")
    assert cheese_position["remaining_quantity"] == Decimal("0.000")
    assert cheese_position["remaining_cif"] == Decimal("0.00")

    user = get_user_model().objects.create_user(
        username="e132-auto-viewer",
        email="e132-auto-viewer@example.com",
        password="RoleP@ssw0rd123",
    )
    user.groups.add(
        Group.objects.get_or_create(name="LICENSE_VIEWER")[0],
        Group.objects.get_or_create(name="REPORT_VIEWER")[0],
    )
    client = APIClient()
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}",
    )

    detail = client.get(reverse("license:licenses-detail", args=[license_obj.pk]))
    assert detail.status_code == 200
    operational = detail.data["operational_reconciliation"]
    assert Decimal(operational["actual_boe_cif"]) == Decimal("18.00")
    assert Decimal(operational["actual_allotment_cif"]) == Decimal("9.00")
    assert Decimal(operational["actual_balance_cif"]) == Decimal("973.00")
    assert Decimal(operational["new_reconciled_planned_cif"]) == Decimal("532.00")
    assert Decimal(operational["total_accounted_cif"]) == Decimal("559.00")
    assert Decimal(operational["final_balance_cif"]) == Decimal("441.00")

    pivot = ItemPivotReportView().generate_report(
        min_balance=-10 ** 9,
        license_status="all",
        sion_norm="E132",
        license_numbers=[license_obj.license_number],
    )
    pivot_license = next(
        item
        for row in pivot["groups"]
        for item in row["licenses"]
        if item["license_id"] == license_obj.pk
    )
    assert Decimal(pivot_license["debited_cif"]) == Decimal("18.00")
    assert Decimal(pivot_license["allotted_cif"]) == Decimal("9.00")
    assert Decimal(pivot_license["planned_cif"]) == Decimal("532.00")
    pivot_cells = {cell["canonical_item_id"]: cell for cell in pivot_license["items"].values()}
    assert Decimal(pivot_cells[pko_target.pk]["boe_used_cif"]) == Decimal("18.00")
    assert Decimal(pivot_cells[pko_target.pk]["allotted_cif"]) == Decimal("9.00")
    assert Decimal(pivot_cells[pko_target.pk]["planned_cif"]) == Decimal("72.00")
    assert Decimal(pivot_cells[cheese_target.pk]["planned_cif"]) == Decimal("330.00")
    assert Decimal(pivot_cells[apple_target.pk]["planned_cif"]) == Decimal("130.00")

    item_report = client.get(
        "/api/reports/item-report/",
        {
            "license_status": "all",
            "min_balance": "0",
            "planning_status": "all",
            "license_numbers": license_obj.license_number,
        },
    )
    assert item_report.status_code == 200
    item_report_data = item_report.json()
    report_rows = {row["serial_number"]: row for row in item_report_data["items"]}
    assert Decimal("532.00") == sum(
        (Decimal(str(row["planned_cif"])) for row in item_report_data["items"]),
        Decimal("0"),
    )
    assert Decimal(str(report_rows[1]["planned_cif"])) == Decimal("130.00")
    assert Decimal(str(report_rows[2]["planned_cif"])) == Decimal("402.00")

    overview = get_overview_counts(license_obj)["summary"]
    assert overview["total_boes"] == 1
    assert overview["total_allotments"] == 1
    assert Decimal(str(overview["total_planned_cif"])) == Decimal("532.00")
