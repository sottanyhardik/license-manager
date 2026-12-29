from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.core.models import (
    CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemNameChildMembership,
    ItemNameModel, ItemNameNormMembership, SionNormClassModel,
)
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.services.item_group_attribution import attribute_boe_documents
from apps.license.services.item_pivot_service import ItemPivotService
from apps.license.services.norm_import_mapping import apply_inherited
from apps.license.services.planning_item_groups import configured_planning_children


@pytest.fixture
def world(db, settings):
    settings.MDS_ENABLED = False
    company = CompanyModel.objects.create(iec="TESTNORM01", name="Norm hierarchy exporter")
    head = HeadSIONNormsModel.objects.create(name="Norm hierarchy")
    shared = ItemNameModel.objects.create(name="Shared Palm Kernel Oil")
    hsn = HSCodeModel.objects.create(hs_code="15119020")
    user = get_user_model().objects.create_superuser("norm-admin", "norm@example.test", "password")
    client = APIClient()
    client.force_authenticate(user)

    def source_for(norm, serial=1, description="Relevant oils", code=hsn, licence=None):
        if licence is None:
            licence = LicenseDetailsModel.objects.create(
                license_number=f"NORM-{norm.norm_class}",
                license_date=date.today(), license_expiry_date=date.today() + timedelta(days=30), exporter=company,
            )
            LicenseExportItemModel.objects.create(license=licence, norm_class=norm, cif_fc=1000)
        source = LicenseImportItemsModel.objects.create(
            license=licence, serial_number=serial, description=description, hs_code=code,
            quantity=100, available_quantity=100, cif_fc=200,
        )
        return licence, source

    cases = []
    for code, label in (("E126", "Relevant Fats and Oils"), ("E132", "Vegetable Oil")):
        norm, _ = SionNormClassModel.objects.get_or_create(norm_class=code, defaults={"head_norm": head, "is_active": True})
        parent = ItemNameModel.objects.create(name=f"{label} Test")
        scope = ItemNameNormMembership.objects.create(norm=norm, parent=parent)
        membership = ItemNameChildMembership.objects.create(norm_parent=scope, product=shared)
        licence, source = source_for(norm)
        cases.append((norm, parent, scope, membership, licence, source))
    return client, company, shared, cases, source_for


def _confirm(client, norm, scope, licence, source):
    path = f"/api/licenses/{licence.pk}/norm-item-mapping/"
    preview = client.get(path)
    assert preview.status_code == 200, preview.data
    assert preview.data["norm_id"] == norm.pk
    assert preview.data["rows"][0]["suggested_parent_id"] is None
    response = client.post(path, {
        "norm": norm.pk, "changes": [{"id": source.pk, "parent_id": scope.pk, "revision": 0}],
    }, format="json")
    assert response.status_code == 200, response.data
    source.refresh_from_db()
    assert source.confirmed_norm_parent_id == scope.pk


def test_same_exact_product_plans_and_debits_stay_separate_by_norm(world):
    client, company, shared, cases, _ = world
    licence_ids = [case[-2].pk for case in cases]
    baseline = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(licence_ids)
    for norm, parent, scope, membership, licence, source in cases:
        _confirm(client, norm, scope, licence, source)
        assert list(source.items.values_list("pk", flat=True)) == [parent.pk]
        assert configured_planning_children([source])[source.pk][0]["child_membership_id"] == membership.pk
        for _ in range(2):
            response = client.post("/api/license-item-plans/bulk-upsert/", {
                "license": licence.pk, "planning_group": source.pk,
                "lines": [{"import_item": source.pk, "item_name": shared.pk,
                           "child_membership_id": membership.pk, "planned_quantity": 30, "unit_price": 2}],
            }, format="json")
            assert response.status_code == 200, response.data
        plan = LicenseItemPlan.objects.get(import_item=source)
        assert (plan.norm_parent_id, plan.child_membership_id, plan.planned_quantity) == (scope.pk, membership.pk, 30)

    from apps.license.services.product_intelligence.mapping_workspace import pending_occurrences

    assert ("Relevant oils", "15119020") not in pending_occurrences()
    assert LicenseBalanceCalculator.calculate_financial_balance_for_licenses(licence_ids) == baseline
    documents = []
    first = cases[0]
    allotment = AllotmentModel.objects.create(company=company, item_name="Original PKO allotment")
    AllotmentItems.objects.create(
        allotment=allotment, item=first[-1], plan_line=LicenseItemPlan.objects.get(import_item=first[-1]),
        planning_target_item=shared, child_membership=first[3], qty=5, cif_fc=10,
    )
    for index, (_norm, _parent, _scope, membership, _licence, source) in enumerate(cases, 1):
        boe = BillOfEntryModel.objects.create(
            company=company, bill_of_entry_number=f"NORM-BOE-{index}", bill_of_entry_date=date.today(),
            exchange_rate=80, product_name=shared.name,
        )
        debit = RowDetails.objects.create(
            bill_of_entry=boe, sr_number=source, transaction_type=DEBIT, qty=index * 10, cif_fc=index * 20,
        )
        documents.append((boe, debit, membership))

    posted_balance = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(licence_ids)
    attribute_boe_documents([boe.pk for boe, _, _ in documents], apply=True)
    for boe, debit, membership in documents:
        debit.refresh_from_db()
        assert debit.child_membership_id == membership.pk
        assert debit.bill_of_entry.product_name == boe.product_name == shared.name
    assert LicenseBalanceCalculator.calculate_financial_balance_for_licenses(licence_ids) == posted_balance
    report = ItemPivotService.build([case[-2] for case in cases])
    groups = {group["norm"]: group for notification in report["groups"] for licence in notification["licenses"]
              for group in licence["item_name_groups"]}
    assert set(groups) == {"E126", "E132"}
    for index, (norm, _, scope, membership, _, _) in enumerate(cases, 1):
        group = groups[norm.norm_class]
        assert group["norm_parent_id"] == scope.pk
        assert Decimal(group["entitlement_qty"]) == 100
        assert Decimal(group["boe_qty"]) == index * 10
        child, = group["children"]
        assert child["child_membership_id"] == membership.pk
        assert Decimal(child["planned_qty"]) == 30
        assert Decimal(child["boe_cif"]) == index * 20
        assert Decimal(child["allotted_qty"]) == (5 if index == 1 else 0)
        assert Decimal(child["allotted_cif"]) == (10 if index == 1 else 0)


def test_inheritance_requires_exact_description_hsn_and_norm(world):
    client, _, _, cases, source_for = world
    norm, _, scope, _, licence, source = cases[0]
    _confirm(client, norm, scope, licence, source)
    future = LicenseDetailsModel.objects.create(
        license_number="NORM-EXACT-FUTURE",
        license_date=date.today(), license_expiry_date=date.today() + timedelta(days=30),
    )
    LicenseExportItemModel.objects.create(license=future, norm_class=norm, cif_fc=1000)
    exact = source_for(norm, licence=future)[1]
    wrong_description = source_for(norm, serial=3, description="RELEVANT OILS", licence=licence)[1]
    wrong_hsn = source_for(norm, serial=4, code=HSCodeModel.objects.create(hs_code="15119021"), licence=licence)[1]
    other_norm = source_for(cases[1][0], serial=2, licence=cases[1][-2])[1]
    rows = [exact, wrong_description, wrong_hsn, other_norm]
    apply_inherited(rows)
    for row in rows:
        row.refresh_from_db()
    assert exact.confirmed_norm_parent_id == scope.pk
    assert all(row.confirmed_norm_parent_id is None for row in rows[1:])


def test_ambiguous_norm_is_never_preselected(world):
    client, _, _, cases, _ = world
    licence = cases[0][-2]
    LicenseExportItemModel.objects.create(license=licence, norm_class=cases[1][0], cif_fc=1000)
    response = client.get(f"/api/licenses/{licence.pk}/norm-item-mapping/")
    assert response.status_code == 200
    assert response.data["norm_id"] is None
    assert set(row["norm_class"] for row in response.data["norms"]) == {"E126", "E132"}


def test_verified_unplanned_boe_appears_in_planning_and_pivot_without_reservation(world):
    from apps.license.services.plan_utilization import plan_utilization_rows

    client, company, _, cases, _ = world
    norm, _, scope, _, licence, source = cases[0]
    _confirm(client, norm, scope, licence, source)
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="NORM-UNPLANNED", bill_of_entry_date=date.today(),
        exchange_rate=80, product_name="New approved-scope oil",
    )
    debit = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=source, transaction_type=DEBIT, qty=17, cif_fc=30,
    )
    attribute_boe_documents([boe.pk], apply=True)
    debit.refresh_from_db()
    assert debit.child_membership.norm_parent_id == scope.pk
    assert not LicenseItemPlan.objects.filter(import_item=source).exists()
    plan_row, = plan_utilization_rows(licence)
    assert plan_row["norm_boe_exceptions"] == [
        {"product": boe.product_name, "quantity": "17.000", "status": "unplanned debit"},
    ]
    report = ItemPivotService.build([licence])["groups"][0]["licenses"][0]
    group, = report["item_name_groups"]
    child, = group["children"]
    assert child["unplanned_debit"] and Decimal(child["planned_qty"]) == 0
    assert Decimal(group["entitlement_qty"]) == 100
    assert Decimal(group["boe_qty"]) == 17


def test_explicit_licence_only_edit_keeps_the_exact_norm_approval(world):
    from apps.license.models import NormImportApproval

    client, _, _, cases, _ = world
    norm, _, scope, _, licence, source = cases[0]
    _confirm(client, norm, scope, licence, source)
    other = ItemNameNormMembership.objects.create(
        norm=norm, parent=ItemNameModel.objects.create(name="Standalone Oils"),
    )
    path = f"/api/licenses/{licence.pk}/norm-item-mapping/"
    change = {"id": source.pk, "parent_id": other.pk, "revision": source.mapping_source_revision}
    result = client.post(path, {
        "norm": norm.pk, "changes": [{**change, "licence_only": True}],
    }, format="json")
    assert result.status_code == 200, result.data
    source.refresh_from_db()
    assert source.confirmed_norm_parent_id == other.pk
    assert NormImportApproval.objects.get(norm=norm).norm_parent_id == scope.pk
    assert configured_planning_children([source]) == {}
    history = client.get(f"{path}{source.pk}/history/")
    assert history.status_code == 200
    assert history.data["events"][0]["action"] == "norm_import_mapping_local"


def test_editing_a_confirmed_mapping_defaults_to_all_matching_records(world):
    """Owner 2026-12-23: without licence-only, the new parent replaces the shared approval and every confirmed peer follows."""
    from apps.license.models import NormImportApproval

    client, company, _, cases, source_for = world
    norm, _, scope, _, licence, source = cases[0]
    _confirm(client, norm, scope, licence, source)
    peer_licence = LicenseDetailsModel.objects.create(
        license_number="NORM-PEER", license_date=date.today(), license_expiry_date=date.today() + timedelta(days=30), exporter=company,
    )
    LicenseExportItemModel.objects.create(license=peer_licence, norm_class=norm, cif_fc=1000)
    _, peer = source_for(norm, licence=peer_licence)
    _confirm_peer = client.post(f"/api/licenses/{peer_licence.pk}/norm-item-mapping/", {
        "norm": norm.pk, "changes": [{"id": peer.pk, "parent_id": scope.pk, "revision": 0}]}, format="json")
    assert _confirm_peer.status_code == 200, _confirm_peer.data
    other = ItemNameNormMembership.objects.create(norm=norm, parent=ItemNameModel.objects.create(name="Standalone Oils"))
    source.refresh_from_db()
    result = client.post(f"/api/licenses/{licence.pk}/norm-item-mapping/", {
        "norm": norm.pk, "changes": [{"id": source.pk, "parent_id": other.pk, "revision": source.mapping_source_revision}],
    }, format="json")
    assert result.status_code == 200, result.data
    assert result.data["edited"] == {"records": 1, "licences": 1, "skipped": 0}
    source.refresh_from_db()
    peer.refresh_from_db()
    assert source.confirmed_norm_parent_id == peer.confirmed_norm_parent_id == other.pk
    assert list(peer.items.values_list("pk", flat=True)) == [other.parent_id]
    assert NormImportApproval.objects.get(norm=norm).norm_parent_id == other.pk
    history = client.get(f"/api/licenses/{peer_licence.pk}/norm-item-mapping/{peer.pk}/history/")
    assert history.data["events"][0]["action"] == "norm_import_mapping_edited"


def test_confirmed_norm_decision_alone_does_not_block_auto_plan(world):
    """Owner 2026-12-23: only existing norm-scoped plan lines (manual allocations) block a licence-wide Auto Plan."""
    from apps.license.services.planning_item_groups import manual_norm_planning_license_ids

    client, _, _, cases, _ = world
    norm, _, scope, membership, licence, source = cases[0]
    _confirm(client, norm, scope, licence, source)
    assert manual_norm_planning_license_ids([licence.pk]) == set()
    LicenseItemPlan.objects.create(
        license=licence, import_item=source, item_name=membership.product, norm_parent=scope, child_membership=membership,
        planned_quantity=Decimal("1"), unit_price=Decimal("1"), planned_cif_fc=Decimal("1"),
    )
    assert manual_norm_planning_license_ids([licence.pk]) == {licence.pk}


def test_head_named_boe_stays_unambiguous_when_the_document_spans_unscoped_licences(world):
    """A BOE product named like the group head is carried by the head even if the same BOE also draws on other licences."""
    from apps.license.services.norm_transaction_attribution import load_norm_attributions

    client, company, _, cases, source_for = world
    norm, parent, scope, _, licence, source = cases[0]
    _confirm(client, norm, scope, licence, source)
    peer_licence = LicenseDetailsModel.objects.create(
        license_number="NORM-HEAD-PEER", license_date=date.today(), license_expiry_date=date.today() + timedelta(days=30), exporter=company,
    )
    LicenseExportItemModel.objects.create(license=peer_licence, norm_class=norm, cif_fc=1000)
    _, peer = source_for(norm, licence=peer_licence)  # no confirmed norm parent: a different scope on the same BOE
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="NORM-HEAD", bill_of_entry_date=date.today(), exchange_rate=80, product_name=parent.name,
    )
    debit = RowDetails.objects.create(bill_of_entry=boe, sr_number=source, transaction_type=DEBIT, qty=5, cif_fc=10)
    RowDetails.objects.create(bill_of_entry=boe, sr_number=peer, transaction_type=DEBIT, qty=5, cif_fc=10)
    attribution = load_norm_attributions([debit], [])[("BOE", debit.pk)]
    assert (attribution.exception, attribution.child_id) == ("", None)


def test_failure_on_a_later_row_rolls_back_the_whole_confirmation(world):
    from unittest import mock

    from apps.license.models import NormImportApproval, ProductIntelAuditEvent
    from apps.license.services import norm_import_mapping as nim

    _, _, _, cases, source_for = world
    norm, _, scope, _, licence, first = cases[0]
    _, second = source_for(norm, serial=2, description="Other oils", licence=licence)
    calls = {"n": 0}
    real = nim._apply

    def fail_on_second(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("store down")
        return real(*args, **kwargs)

    changes = [{"id": row.pk, "parent_id": scope.pk, "revision": 0} for row in (first, second)]
    user = get_user_model().objects.get(username="norm-admin")
    audit_before = ProductIntelAuditEvent.objects.count()
    with mock.patch.object(nim, "_apply", side_effect=fail_on_second), pytest.raises(RuntimeError):
        nim.confirm(licence.pk, norm.pk, changes, user)
    assert calls["n"] == 2  # the first row really was applied before the failure
    for row in (first, second):
        row.refresh_from_db()
        assert row.confirmed_norm_parent_id is None and row.mapping_source_revision == 0
        assert not row.items.exists()
    assert not NormImportApproval.objects.exists() and ProductIntelAuditEvent.objects.count() == audit_before
