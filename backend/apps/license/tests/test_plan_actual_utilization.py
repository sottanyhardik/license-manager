from decimal import Decimal

import pytest

from apps.license.api.serializers.incentive import LicenseItemPlanSerializer
from apps.license.services.plan_actual_utilization import percentage_utilization
from apps.license.tests.test_entitlement_planning_service import World, e126_rules  # noqa: F401 (fixture)
from apps.trade.models import LicenseTrade, LicenseTradeLine


def make_plan(world, rule, name):
    return world.licence.item_plans.create(
        import_item=world.veg, item_name=name, planning_rule=rule,
        planned_quantity=Decimal("123"), planned_cif_fc=Decimal("456"),
        allocation_provenance={
            "percentage": "50",
            "theoretical_target_qty": "425810.130",
            "percentage_target_cif": "2341955.72",
            "theoretical_quantity": "123",
            "theoretical_cif": "456",
        },
    )


def reported(plan):
    return LicenseItemPlanSerializer().get_percentage_utilization(plan)


def debit(world, target, number, qty, cif):
    row = world.boe(number, world.veg, qty, cif, target.name)
    boe = row.bill_of_entry
    boe.planning_target_item = target
    boe.planning_mapping_status = "MAPPED_EXPLICIT"
    boe.save(update_fields=["planning_target_item", "planning_mapping_status"])
    return row


@pytest.mark.django_db
@pytest.mark.parametrize(
    "qty,cif,remaining_qty,remaining_cif,over",
    [
        ("0.000", "0.00", "425810.130", "2341955.72", False),
        ("74107.620", "407591.91", "351702.510", "1934363.81", False),
        ("425810.130", "2341955.72", "0.000", "0.00", False),
        ("425810.131", "2341955.735", "-0.001", "-0.02", True),
    ],
)
def test_entitlement_reconciles_with_actual_debits(e126_rules, qty, cif, remaining_qty, remaining_cif, over):
    sion, names, rule = e126_rules
    world = World(sion, "3411000820")
    olive = make_plan(world, rule, names["OLIVE OIL"])
    pko = make_plan(world, rule, names["PALM KERNEL OIL"])
    world.allot(world.veg, "200", "500", "OLIVE OIL")
    olive.allocation_provenance["source_item_ids"] = [world.veg.pk, world.veg.pk]
    olive.save(update_fields=["allocation_provenance"])
    if Decimal(qty):
        row = debit(world, olive.item_name, "BOE-OLIVE", qty, cif)
    actual = reported(olive)
    assert actual == {
        "target_quantity": "425810.130", "target_cif": "2341955.72",
        "utilized_quantity": qty, "utilized_cif": "2341955.74" if over else cif,
        "remaining_quantity": remaining_qty, "remaining_cif": remaining_cif,
        "over_utilized": over, "issue": None,
    }
    assert reported(pko)["utilized_quantity"] == "0.000"
    if Decimal(qty):
        row.delete()
        assert reported(olive)["utilized_quantity"] == "0.000"


@pytest.mark.django_db
@pytest.mark.parametrize("condition,issue", [
    ("unmapped", "BOE_ATTRIBUTION_REQUIRED"),
    ("overlapping", "BOE_ATTRIBUTION_REQUIRED"),
    ("missing_target_identity", "BOE_ATTRIBUTION_REQUIRED"),
    ("invoice", "INVOICE_ATTRIBUTION_REQUIRED"),
    ("unit", "UNIT_MISMATCH"),
    ("shared_target", "TARGET_ATTRIBUTION_REQUIRED"),
])
def test_missing_attribution_is_distinct_from_zero(e126_rules, condition, issue):
    sion, names, rule = e126_rules
    world = World(sion, "3411000821")
    olive = make_plan(world, rule, names["OLIVE OIL"])
    if condition == "unmapped":
        world.boe("BOE-UNMAPPED", world.veg, "10", "50", "unknown")
    elif condition == "overlapping":
        duplicate = make_plan(world, rule, names["PALM KERNEL OIL"])
        duplicate.item_name = olive.item_name
        duplicate.save(update_fields=["item_name"])
        debit(world, olive.item_name, "BOE-OVERLAP", "10", "50")
    elif condition == "missing_target_identity":
        olive.item_name = None
        olive.save(update_fields=["item_name"])
    elif condition == "invoice":
        trade = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE)
        LicenseTradeLine.objects.create(trade=trade, sr_number=world.veg, qty_kg=10, cif_fc=50)
    elif condition == "unit":
        sibling = world.licence.import_license.create(serial_number=99, unit="NOS")
        olive.allocation_provenance["source_item_ids"] = [world.veg.pk, sibling.pk]
        olive.save(update_fields=["allocation_provenance"])
    else:
        olive.allocation_provenance.update(source_quantity_share="50", source_quantity_share_total="100")
        olive.save(update_fields=["allocation_provenance"])
    actual = reported(olive)
    assert actual["issue"] == issue
    assert actual["utilized_quantity"] is actual["utilized_cif"] is None
    assert actual["remaining_quantity"] is actual["remaining_cif"] is None
    if condition in ("unmapped", "overlapping"):
        diagnostic = actual["boe_diagnostics"]
        assert (diagnostic["count"], Decimal(diagnostic["quantity"]), diagnostic["cif"]) == (1, Decimal("10"), "50.00")
        record, = diagnostic["records"]
        assert record["boe_number"] == ("BOE-UNMAPPED" if condition == "unmapped" else "BOE-OVERLAP")
        assert record["boe_id"] and record["source_item_id"] == world.veg.pk
        assert record["reason"] == ("UNMAPPED_AMBIGUOUS" if condition == "unmapped" else "MULTIPLE_PLANNING_LINES")



@pytest.mark.django_db
def test_hidden_boe_excluded_and_restore_counts_it_once(e126_rules):
    from django.contrib.auth import get_user_model

    from apps.bill_of_entry.services.boe_service import hide_boe, restore_boe

    sion, names, rule = e126_rules
    world = World(sion, "3411000822")
    olive = make_plan(world, rule, names["OLIVE OIL"])
    row = debit(world, olive.item_name, "BOE-HIDDEN", "10", "50")
    user = get_user_model().objects.create_superuser(username="plan_utilization_owner")
    hide_boe(row.bill_of_entry, user=user, reason="Previous owner")
    assert reported(olive)["utilized_quantity"] == "0.000"
    restore_boe(row.bill_of_entry, user=user, reason="Restored")
    assert reported(olive)["utilized_quantity"] == "10.000"
    trade = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE)
    LicenseTradeLine.objects.create(trade=trade, sr_number=world.veg, qty_kg=10, cif_fc=50)
    trade.boes.add(row.bill_of_entry)
    assert reported(olive)["utilized_quantity"] == "10.000"
    hide_boe(row.bill_of_entry, user=user, reason="Previous owner")
    assert reported(olive)["issue"] == "INVOICE_ATTRIBUTION_REQUIRED"


@pytest.mark.django_db
def test_formal_invoice_allocation_and_reversal(e126_rules):
    from apps.reconciliation.models import InvoiceBOEAllocation

    sion, names, rule = e126_rules
    world = World(sion, "3411000823")
    olive = make_plan(world, rule, names["OLIVE OIL"])
    debit_row = debit(world, olive.item_name, "BOE-INVOICE", "10", "50")
    trade = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE)
    line = LicenseTradeLine.objects.create(trade=trade, sr_number=world.veg, qty_kg=10, cif_fc=50)
    allocation = InvoiceBOEAllocation.objects.create(
        trade_line=line, row_details=debit_row, allocated_qty=10, allocated_cif_fc=50,
    )
    assert reported(olive)["utilized_cif"] == "50.00"
    line.cif_fc = Decimal("60")
    line.save(update_fields=["cif_fc"])
    assert reported(olive)["issue"] == "INVOICE_ATTRIBUTION_REQUIRED"
    line.cif_fc = Decimal("50")
    line.qty_kg = Decimal("0")
    line.save(update_fields=["cif_fc", "qty_kg"])
    assert reported(olive)["utilized_cif"] == "50.00"
    allocation.status = InvoiceBOEAllocation.STATUS_REVERSED
    allocation.is_current = False
    allocation.save(update_fields=["status", "is_current"])
    assert reported(olive)["issue"] == "INVOICE_ATTRIBUTION_REQUIRED"


@pytest.mark.django_db
def test_subcent_overage_remains_flagged(e126_rules):
    sion, names, rule = e126_rules
    world = World(sion, "3411000824")
    olive = make_plan(world, rule, names["OLIVE OIL"])
    debit(world, olive.item_name, "BOE-SUBCENT", "425810.130", "2341955.721")
    assert reported(olive)["remaining_cif"] == "0.00"
    assert reported(olive)["over_utilized"] is True


def test_equal_half_cent_values_round_consistently():
    result = percentage_utilization(
        Decimal("1"), Decimal("1.005"),
        {"boe_used_quantity": Decimal("1"), "boe_used_cif": Decimal("1.005"), "issue": None},
    )
    assert result["target_cif"] == result["utilized_cif"] == "1.01"
    assert result["remaining_cif"] == "0.00"
    assert result["over_utilized"] is False
