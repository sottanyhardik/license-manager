from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = ("license", "0075_dgft_transfer_lookup")
BEFORE_BOE_PROVENANCE = ("license", "0080_universal_allocation_config")


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.mark.django_db(transaction=True)
def test_allocation_migration_roundtrip_preserves_existing_debits_plans_and_reservations():
    leaves = MigrationExecutor(connection).loader.graph.leaf_nodes()
    # incentives' ledger migration needs a later licence migration, so it would block the rollback.
    legacy_targets = [node for node in leaves if node[0] not in {"license", "incentives"}] + [BEFORE]
    try:
        legacy = _migrate(legacy_targets)
        licence = legacy.get_model("license", "LicenseDetailsModel").objects.create(license_number="MIGRATION-FIXTURE")
        source = legacy.get_model("license", "LicenseImportItemsModel").objects.create(
            license_id=licence.pk, serial_number=1, quantity=Decimal("100"), cif_fc=Decimal("300"),
        )
        boe = legacy.get_model("bill_of_entry", "BillOfEntryModel").objects.create(bill_of_entry_number="MIG-FIXTURE")
        row = legacy.get_model("bill_of_entry", "RowDetails").objects.create(
            sr_number_id=source.pk, bill_of_entry_id=boe.pk, qty=Decimal("5.123"), cif_fc=Decimal("12.345"),
        )
        target = legacy.get_model("core", "ItemNameModel").objects.create(name="MIGRATION FIXTURE TARGET")
        plan = legacy.get_model("license", "LicenseItemPlan").objects.create(
            import_item_id=source.pk, license_id=licence.pk, item_name_id=target.pk,
            planned_quantity=Decimal("40.000"), planned_cif_fc=Decimal("60.00"),
        )
        company = legacy.get_model("core", "CompanyModel").objects.create(iec="MIGFIXTURE")
        allotment = legacy.get_model("allotment", "AllotmentModel").objects.create(company_id=company.pk, item_name="Migration fixture")
        reservation = legacy.get_model("allotment", "AllotmentItems").objects.create(
            allotment_id=allotment.pk, item_id=source.pk, plan_line_id=plan.pk,
            qty=Decimal("3.123"), cif_fc=Decimal("8.90"),
        )
        boe.allotment.add(allotment)
        formal_link = legacy.get_model("reconciliation", "BOEAllotmentAllocation").objects.create(
            row_details_id=row.pk, allotment_item_id=reservation.pk,
            allocated_qty=Decimal("2.1234"), allocated_cif_fc=Decimal("5.678"),
        )

        def assert_preserved(apps):
            assert apps.get_model("bill_of_entry", "RowDetails").objects.values_list(
                "bill_of_entry_id", "sr_number_id", "qty", "cif_fc",
            ).get(pk=row.pk) == (boe.pk, source.pk, Decimal("5.123"), Decimal("12.345"))
            assert apps.get_model("license", "LicenseItemPlan").objects.values_list(
                "import_item_id", "item_name_id", "planned_quantity", "planned_cif_fc",
            ).get(pk=plan.pk) == (source.pk, target.pk, Decimal("40.000"), Decimal("60.00"))
            assert apps.get_model("allotment", "AllotmentItems").objects.values_list(
                "allotment_id", "item_id", "plan_line_id", "qty", "cif_fc",
            ).get(pk=reservation.pk) == (allotment.pk, source.pk, plan.pk, Decimal("3.123"), Decimal("8.90"))
            assert apps.get_model("reconciliation", "BOEAllotmentAllocation").objects.values_list(
                "row_details_id", "allotment_item_id", "allocated_qty", "allocated_cif_fc",
            ).get(pk=formal_link.pk) == (row.pk, reservation.pk, Decimal("2.1234"), Decimal("5.678"))
            assert apps.get_model("bill_of_entry", "BillOfEntryModel").objects.get(pk=boe.pk).allotment.filter(
                pk=allotment.pk,
            ).exists()

        current = _migrate(leaves)
        assert_preserved(current)
        configuration = current.get_model("license", "LicenceAllocationConfiguration").objects.create(
            license_id=licence.pk, name="Migration example",
        )
        run = current.get_model("license", "AllocationRun").objects.create(
            license_id=licence.pk, configuration_id=configuration.pk, configuration_version=1,
        )
        detail = current.get_model("license", "AllocationDetail").objects.create(
            run_id=run.pk, source_import_item_id=source.pk, target_item_id=target.pk,
            quantity=Decimal("40"), cif=Decimal("60"), actual_rate=Decimal("1.5"),
        )
        utilisation = current.get_model("license", "AllocationDetailBoeUtilisation").objects.create(
            allocation_detail_id=detail.pk, plan_line_id=plan.pk, boe_item_id=row.pk,
            boe_item_snapshot_id=row.pk, source_import_item_id=source.pk, target_item_id=target.pk,
            utilised_quantity=Decimal("5.123"), utilised_cif=Decimal("12.345"),
        )
        utilisation.refresh_from_db()
        assert utilisation.utilised_cif == Decimal("12.345")

        before_provenance = [node for node in leaves if node[0] != "license"] + [BEFORE_BOE_PROVENANCE]
        rolled_back = _migrate(before_provenance)
        assert_preserved(rolled_back)
        assert rolled_back.get_model("license", "AllocationDetail").objects.filter(
            pk=detail.pk, run_id=run.pk, source_import_item_id=source.pk,
        ).exists()
        assert_preserved(_migrate(legacy_targets))
        assert_preserved(_migrate(leaves))
    finally:
        _migrate(leaves)
