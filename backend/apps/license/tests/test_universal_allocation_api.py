from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import (
    AllocationDetail,
    AllocationDetailBoeUtilisation,
    AllocationRun,
    LicenseDetailsModel,
    LicenseImportItemsModel,
    LicenseItemPlan,
)
from apps.license.services.allocation_boe_utilisation import (
    bind_row_details_to_committed_allocation,
    clear_boe_utilisation,
)

pytestmark = pytest.mark.django_db


def _client():
    user = get_user_model().objects.create_user(username="universal-allocation-api")
    group, _ = Group.objects.get_or_create(name="LICENSE_MANAGER")
    user.groups.add(group)
    client = APIClient()
    client.force_authenticate(user)
    return client


def _fixture():
    head = HeadSIONNormsModel.objects.create(name="GENERIC TEST HEAD")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="GX901", is_active=True)
    license_obj = LicenseDetailsModel.objects.create(license_number="GENERIC-LIC-901")
    source = LicenseImportItemsModel.objects.create(
        license=license_obj,
        serial_number=1,
        description="Generic source material",
        quantity=Decimal("100.000"),
        available_quantity=Decimal("100.000"),
        cif_fc=Decimal("300.00"),
        available_value=Decimal("300.00"),
    )
    target_a = ItemNameModel.objects.create(name="GENERIC TARGET A")
    target_b = ItemNameModel.objects.create(name="GENERIC TARGET B")
    return license_obj, sion, source, target_a, target_b


def _create_configuration(client, license_obj, sion, target_a, target_b):
    response = client.post(
        reverse("license:allocation-configurations-list"),
        {
            "license": license_obj.pk,
            "sion": sion.pk,
            "name": "Generic configurable allocation",
            "allocation_method": "PERCENTAGE_SPLIT",
            "percentage_basis": "INITIAL_TOTAL_IMPORT_QUANTITY",
            "shortfall_behaviour": "KEEP_UNALLOCATED",
            "targets": [
                {"target_item": target_a.pk, "name": "Target A", "priority": 1, "percentage": "40.0000", "unit_price": "1.50", "is_active": True},
                {"target_item": target_b.pk, "name": "Target B", "priority": 2, "percentage": "40.0000", "max_rate": "4.00", "is_active": True},
            ],
            "price_bands": [],
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    return response.json()


def _published_committed_run(client, source, target_a, target_b):
    license_obj = source.license
    head = HeadSIONNormsModel.objects.create(name=f"GENERIC HEAD {source.pk}")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class=f"GX{source.pk}", is_active=True)
    config = _create_configuration(client, license_obj, sion, target_a, target_b)
    publish = client.post(reverse("license:allocation-configurations-publish", args=[config["id"]]), {}, format="json")
    assert publish.status_code == 200, publish.json()
    commit = client.post(
        reverse("license:allocation-configurations-commit-run", args=[config["id"]]),
        {"source": {"source_import_item": source.pk}},
        format="json",
    )
    assert commit.status_code == 201, commit.json()
    return AllocationRun.objects.get(pk=commit.json()["run"])


def _boe_row(source, target, *, number, qty, cif):
    boe = BillOfEntryModel.objects.create(
        bill_of_entry_number=number,
        planning_target_item=target,
        planning_mapping_status="MAPPED_EXPLICIT",
        planning_mapping_source="TEST",
    )
    return RowDetails.objects.create(
        bill_of_entry=boe,
        sr_number=source,
        qty=Decimal(str(qty)),
        cif_fc=Decimal(str(cif)),
        cif_inr=Decimal(str(cif)),
    )


def test_simulation_does_not_persist_allocation_run():
    client = _client()
    license_obj, sion, _source, target_a, target_b = _fixture()
    config = _create_configuration(client, license_obj, sion, target_a, target_b)

    response = client.post(
        reverse("license:allocation-configurations-simulate", args=[config["id"]]),
        {"source": {"quantity": "100.000", "cif": "300.00", "unit": "KG", "currency": "USD"}},
        format="json",
    )

    assert response.status_code == 200, response.json()
    assert response.json()["is_simulation"] is True
    assert AllocationRun.objects.count() == 0
    assert AllocationDetail.objects.count() == 0


def test_commit_run_requires_published_configuration_and_is_idempotent_for_source_version():
    client = _client()
    license_obj, sion, source, target_a, target_b = _fixture()
    config = _create_configuration(client, license_obj, sion, target_a, target_b)

    draft_response = client.post(
        reverse("license:allocation-configurations-commit-run", args=[config["id"]]),
        {"source": {"source_import_item": source.pk}},
        format="json",
    )
    assert draft_response.status_code == 400
    assert AllocationRun.objects.count() == 0

    publish = client.post(reverse("license:allocation-configurations-publish", args=[config["id"]]), {}, format="json")
    assert publish.status_code == 200, publish.json()

    first = client.post(
        reverse("license:allocation-configurations-commit-run", args=[config["id"]]),
        {"source": {"source_import_item": source.pk}},
        format="json",
    )
    assert first.status_code == 201, first.json()
    run_id = first.json()["run"]
    assert AllocationRun.objects.count() == 1
    assert AllocationDetail.objects.count() == 2
    assert AllocationRun.objects.get(pk=run_id).result_summary["allocated_quantity"] == "80.000"
    assert LicenseItemPlan.objects.count() == 2
    assert set(LicenseItemPlan.objects.values_list("allocation_provenance__strategy", flat=True)) == {"UNIVERSAL_ALLOCATION"}
    assert set(LicenseItemPlan.objects.values_list("planned_cif_fc", flat=True)) == {Decimal("60.00"), Decimal("160.00")}

    second = client.post(
        reverse("license:allocation-configurations-commit-run", args=[config["id"]]),
        {"source": {"source_import_item": source.pk}},
        format="json",
    )
    assert second.status_code == 201, second.json()
    assert second.json()["run"] == run_id
    assert AllocationRun.objects.count() == 1
    assert AllocationDetail.objects.count() == 2
    assert LicenseItemPlan.objects.count() == 2
    assert sorted(AllocationDetail.objects.values_list("quantity", flat=True)) == [Decimal("40.000"), Decimal("40.000")]


def test_boe_row_binds_to_committed_allocation_detail_and_plan_line_with_partial_utilisation():
    client = _client()
    license_obj, _sion, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    detail = AllocationDetail.objects.get(target_item=target_a)
    plan = LicenseItemPlan.objects.get(allocation_provenance__allocation_detail_id=detail.pk)
    row = _boe_row(source, target_a, number="GEN-BOE-1", qty="10.000", cif="15.00")

    utilisation = bind_row_details_to_committed_allocation(row)

    detail.refresh_from_db()
    assert utilisation.allocation_detail_id == detail.pk
    assert utilisation.plan_line_id == plan.pk
    assert utilisation.source_import_item_id == source.pk
    assert utilisation.target_item_id == target_a.pk
    assert utilisation.utilised_quantity == Decimal("10.000")
    assert utilisation.utilised_cif == Decimal("15.00")
    assert utilisation.boe_item_snapshot_id == row.pk
    assert detail.boe_item_id == row.pk


def test_boe_row_binding_is_idempotent_for_same_row_update():
    client = _client()
    _license_obj, _sion, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    row = _boe_row(source, target_a, number="GEN-BOE-2", qty="10.000", cif="15.00")

    bind_row_details_to_committed_allocation(row)
    row.qty = Decimal("12.000")
    row.cif_fc = Decimal("18.00")
    row.save()
    bind_row_details_to_committed_allocation(row)

    assert AllocationDetailBoeUtilisation.objects.count() == 1
    utilisation = AllocationDetailBoeUtilisation.objects.get()
    assert utilisation.utilised_quantity == Decimal("12.000")
    assert utilisation.utilised_cif == Decimal("18.00")


def test_boe_rows_cannot_consume_committed_allocation_beyond_capacity():
    client = _client()
    _license_obj, _sion, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    first = _boe_row(source, target_a, number="GEN-BOE-3", qty="30.000", cif="45.00")
    second = _boe_row(source, target_a, number="GEN-BOE-4", qty="11.000", cif="16.50")
    bind_row_details_to_committed_allocation(first)

    with pytest.raises(ValidationError, match="exceeds committed allocation detail quantity"):
        bind_row_details_to_committed_allocation(second)

    assert AllocationDetailBoeUtilisation.objects.count() == 1


def test_boe_row_wrong_source_item_does_not_cross_consume_matching_target():
    client = _client()
    license_obj, _sion, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    wrong_source = LicenseImportItemsModel.objects.create(
        license=license_obj,
        serial_number=2,
        description="Different generic source material",
        quantity=Decimal("100.000"),
        available_quantity=Decimal("100.000"),
        cif_fc=Decimal("300.00"),
        available_value=Decimal("300.00"),
    )
    row = _boe_row(wrong_source, target_a, number="GEN-BOE-5", qty="10.000", cif="15.00")

    assert bind_row_details_to_committed_allocation(row) is None
    assert AllocationDetailBoeUtilisation.objects.count() == 0


def test_boe_row_deletion_releases_allocation_detail_utilisation():
    client = _client()
    _license_obj, _sion, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    detail = AllocationDetail.objects.get(target_item=target_a)
    row = _boe_row(source, target_a, number="GEN-BOE-6", qty="10.000", cif="15.00")
    bind_row_details_to_committed_allocation(row)

    clear_boe_utilisation(row.pk)

    detail.refresh_from_db()
    utilisation = AllocationDetailBoeUtilisation.objects.get(boe_item_snapshot_id=row.pk)
    assert utilisation.boe_item_id is None
    assert utilisation.metadata["released_reason"] == "DELETED"
    assert detail.boe_item_id is None


def test_boe_write_and_recommit_preserve_exact_debit_identity():
    from apps.bill_of_entry.services.boe_service import save_boe_with_rows

    client = _client()
    _, _, source, target_a, target_b = _fixture()
    run = _published_committed_run(client, source, target_a, target_b)
    detail = run.details.get(target_item=target_a)
    boe = save_boe_with_rows(
        validated_data={"bill_of_entry_number": "GEN-BOE-WRITE", "planning_target_item": target_a},
        item_rows=[{"sr_number": source, "qty": Decimal("11"), "cif_fc": Decimal("15.005")}],
    )
    row = boe.item_details.get()
    link = AllocationDetailBoeUtilisation.objects.get(boe_item=row)
    assert link.allocation_detail_id == detail.pk
    assert link.utilised_cif == Decimal("15.005")
    assert link.utilised_quantity == Decimal("11.000")

    repeated = client.post(
        reverse("license:allocation-configurations-commit-run", args=[run.configuration_id]),
        {"source": {"source_import_item": source.pk}},
        format="json",
    )
    assert repeated.status_code == 201, repeated.json()
    link.refresh_from_db()
    assert link.allocation_detail_id == detail.pk
    assert link.boe_item_snapshot_id == row.pk


def test_boe_write_rolls_back_cif_overuse_without_quantity_overuse():
    from rest_framework.exceptions import ValidationError as APIValidationError

    from apps.bill_of_entry.services.boe_service import save_boe_with_rows

    client = _client()
    _, _, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    with pytest.raises(APIValidationError, match="exceeds committed allocation detail CIF"):
        save_boe_with_rows(
            validated_data={"bill_of_entry_number": "GEN-CIF-OVER", "planning_target_item": target_a},
            item_rows=[{"sr_number": source, "qty": Decimal("1"), "cif_fc": Decimal("60.001")}],
        )
    assert not BillOfEntryModel.objects.filter(bill_of_entry_number="GEN-CIF-OVER").exists()


def test_boe_reversal_and_delete_release_capacity_and_keep_original_snapshot():
    from apps.bill_of_entry.services.boe_service import save_boe_with_rows
    from apps.core.constants import CREDIT, DEBIT

    client = _client()
    _, _, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    row = _boe_row(source, target_a, number="GEN-BOE-REV", qty="10", cif="15")
    link = bind_row_details_to_committed_allocation(row)
    row_id = row.pk

    for transaction_type, expected_active_id in [(CREDIT, None), (DEBIT, row_id)]:
        save_boe_with_rows(
            instance=row.bill_of_entry,
            validated_data={},
            item_rows=[{"id": row_id, "sr_number": source, "transaction_type": transaction_type}],
        )
        link.refresh_from_db()
        assert link.boe_item_id == expected_active_id
        assert link.boe_item_snapshot_id == row_id
        assert link.utilised_cif == Decimal("15.00")

    row.delete()
    link.refresh_from_db()
    link.allocation_detail.refresh_from_db()
    assert link.boe_item_id is None
    assert link.boe_item_snapshot_id == row_id
    assert link.allocation_detail.boe_item_id is None


def test_boe_edit_cannot_move_bound_debit_to_unrelated_source():
    from rest_framework.exceptions import ValidationError as APIValidationError

    from apps.bill_of_entry.services.boe_service import save_boe_with_rows

    client = _client()
    licence, _, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    other = LicenseImportItemsModel.objects.create(license=licence, serial_number=2, quantity=100, cif_fc=300)
    row = _boe_row(source, target_a, number="GEN-BOE-SWAP", qty="10", cif="15")
    bind_row_details_to_committed_allocation(row)

    with pytest.raises(APIValidationError, match="original import item"):
        save_boe_with_rows(
            instance=row.bill_of_entry,
            validated_data={},
            item_rows=[{"id": row.pk, "sr_number": other}],
        )
    row.refresh_from_db()
    assert row.sr_number_id == source.pk


def test_configured_price_bands_apply_to_simulated_and_committed_result():
    client = _client()
    licence, sion, source, target_a, _target_b = _fixture()
    config = client.post(
        reverse("license:allocation-configurations-list"),
        {
            "license": licence.pk,
            "sion": sion.pk,
            "name": "Rate bands",
            "targets": [{"target_item": target_a.pk, "name": "Banded", "percentage": "50", "max_rate": "5"}],
            "price_bands": [
                {"name": "At boundary", "minimum": "3", "maximum": "4", "target_rate": "2"},
                {"name": "Fallback", "priority": 200, "target_rate": "1"},
            ],
        },
        format="json",
    )
    assert config.status_code == 201, config.json()
    config_id = config.json()["id"]
    simulated = client.post(
        reverse("license:allocation-configurations-simulate", args=[config_id]),
        {"source": {"quantity": "100", "cif": "300"}},
        format="json",
    )
    assert simulated.status_code == 200, simulated.json()
    assert simulated.json()["details"][0]["cif"] == "100.00"
    assert simulated.json()["details"][0]["metadata"]["price_band_name"] == "At boundary"
    assert client.post(reverse("license:allocation-configurations-publish", args=[config_id])).status_code == 200
    committed = client.post(
        reverse("license:allocation-configurations-commit-run", args=[config_id]),
        {"source": {"source_import_item": source.pk}},
        format="json",
    )
    assert committed.status_code == 201, committed.json()
    assert committed.json()["details"][0]["cif"] == "100.00"
    assert AllocationDetail.objects.get(run_id=committed.json()["run"]).cif == Decimal("100.00")


def test_foreign_source_selection_is_rejected_by_configuration_api():
    client = _client()
    licence, sion, _, target_a, _ = _fixture()
    foreign_licence = LicenseDetailsModel.objects.create(license_number="FOREIGN-SOURCE")
    foreign = LicenseImportItemsModel.objects.create(license=foreign_licence)
    response = client.post(
        reverse("license:allocation-configurations-list"),
        {"license": licence.pk, "sion": sion.pk, "name": "Invalid source",
         "config": {"source_import_item_ids": [foreign.pk]},
         "targets": [{"target_item": target_a.pk, "name": "Target", "percentage": "25"}]},
        format="json",
    )
    assert response.status_code == 400, response.json()


def test_published_configuration_is_immutable_and_viewers_cannot_commit():
    client = _client()
    licence, sion, source, target_a, target_b = _fixture()
    config = _create_configuration(client, licence, sion, target_a, target_b)
    config_id = config["id"]
    detail_url = reverse("license:allocation-configurations-detail", args=[config_id])
    publish_url = reverse("license:allocation-configurations-publish", args=[config_id])
    commit_url = reverse("license:allocation-configurations-commit-run", args=[config_id])
    assert client.post(publish_url).status_code == 200
    assert client.patch(detail_url, {"name": "Changed published name"}, format="json").status_code == 400
    assert client.delete(detail_url).status_code == 400
    assert client.post(publish_url).status_code == 200

    viewer = get_user_model().objects.create_user(username="allocation-viewer")
    group, _ = Group.objects.get_or_create(name="LICENSE_VIEWER")
    viewer.groups.add(group)
    client.force_authenticate(viewer)
    assert client.get(detail_url).status_code == 200
    assert client.post(commit_url, {"source": {"source_import_item": source.pk}}, format="json").status_code == 403
    assert not AllocationRun.objects.exists()


def test_boe_duplicate_source_payload_is_rejected_atomically():
    from rest_framework.exceptions import ValidationError as APIValidationError

    from apps.bill_of_entry.services.boe_service import save_boe_with_rows

    client = _client()
    _, _, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    item = {"sr_number": source, "qty": Decimal("1"), "cif_fc": Decimal("1")}
    with pytest.raises(APIValidationError, match="Duplicate source"):
        save_boe_with_rows(
            validated_data={"bill_of_entry_number": "GEN-DUPLICATE", "planning_target_item": target_a},
            item_rows=[item, item],
        )
    assert not BillOfEntryModel.objects.filter(bill_of_entry_number="GEN-DUPLICATE").exists()


def test_ledger_reprocessing_cannot_overdraw_an_existing_boe_link():
    from apps.core.constants import DEBIT
    from apps.core.scripts.ledger import bulk_get_or_create_boe

    client = _client()
    _, _, source, target_a, target_b = _fixture()
    _published_committed_run(client, source, target_a, target_b)
    row = _boe_row(source, target_a, number="GEN-BOE-LEDGER", qty="10", cif="15")
    link = bind_row_details_to_committed_allocation(row)
    payload = {
        "boe": row.bill_of_entry, "licence": source, "type": DEBIT,
        "qty": Decimal("12.123"), "cif_fc": Decimal("22.345"), "cif_inr": Decimal("22.345"),
    }
    bulk_get_or_create_boe([payload])
    link.refresh_from_db()
    assert link.boe_item_id == row.pk
    assert link.utilised_cif == Decimal("22.345")
    assert link.metadata["history"][0]["cif"] == "15.000"

    with pytest.raises(ValidationError, match="exceeds committed allocation detail CIF"):
        bulk_get_or_create_boe([{**payload, "cif_fc": Decimal("60.001")}])
    row.refresh_from_db()
    assert row.cif_fc == Decimal("22.345")
