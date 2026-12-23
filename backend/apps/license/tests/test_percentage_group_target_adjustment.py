"""Approved in-group reallocation: PKO over-use is covered by Cheese; baseline 40:60 and total preserved."""
from decimal import Decimal

from apps.license.services.percentage_group_solver import solve_balancing_price_group
from apps.license.services.plan_actual_utilization import percentage_utilization

D = Decimal


def _solve(**kw):
    members = [
        {"percentage": D("40"), "configured_max_unit_price": D("1.80"), "member_sequence": 0,
         "actual_used_qty": D("40741.000"), "actual_used_cif": D("68600.32")},   # PKO
        {"percentage": D("60"), "configured_max_unit_price": D("5.50"), "member_sequence": 1,
         "actual_used_qty": D("9504.000"), "actual_used_cif": D("25070.38")},    # Cheese
    ]
    return solve_balancing_price_group(
        base_qty=D("101832.030"), members=members, group_available_cif=D("443141.31"),
        group_target_cif=D("824265.47"), **kw)


def test_reallocation_revises_targets_and_preserves_baseline_and_total():
    result = _solve()
    pko, cheese = result["members"]
    assert (pko["percentage_target_qty"], cheese["percentage_target_qty"]) == (D("40732.812"), D("61099.218"))  # 40:60 baseline kept
    assert (pko["target_adjustment_qty"], cheese["target_adjustment_qty"]) == (D("8.188"), D("-8.188"))
    assert (pko["adjusted_target_qty"], cheese["adjusted_target_qty"]) == (D("40741.000"), D("61091.030"))
    assert pko["adjusted_target_qty"] + cheese["adjusted_target_qty"] == D("101832.030")
    assert pko["adjusted_target_qty"] - pko["actual_used_qty"] == 0
    assert cheese["adjusted_target_qty"] - cheese["actual_used_qty"] == D("51587.030")
    assert cheese["remaining_qty"] == D("51587.030")
    assert pko["remaining_qty"] == 0


def test_solver_is_idempotent_and_actual_cif_untouched():
    first, second = _solve(), _solve()
    assert [m["adjusted_target_qty"] for m in first["members"]] == [m["adjusted_target_qty"] for m in second["members"]]
    assert [m["actual_used_cif"] for m in second["members"]] == [D("68600.32"), D("25070.38")]


def test_no_adjustment_without_overuse():
    members = [
        {"percentage": D("40"), "configured_max_unit_price": D("1.80"), "member_sequence": 0, "actual_used_qty": D("100"), "actual_used_cif": D("180")},
        {"percentage": D("60"), "configured_max_unit_price": D("5.50"), "member_sequence": 1, "actual_used_qty": D("0"), "actual_used_cif": D("0")},
    ]
    res = solve_balancing_price_group(base_qty=D("1000.000"), members=members, group_available_cif=D("10000"), group_target_cif=D("10000"))
    assert all(m["target_adjustment_qty"] == 0 and m["adjusted_target_qty"] == m["percentage_target_qty"] for m in res["members"])


def test_screen_utilisation_uses_adjusted_target_without_overutilised_flag():
    usage = {"issue": None, "boe_used_quantity": D("40741.000"), "boe_used_cif": D("68600.32")}
    out = percentage_utilization(D("40741.000"), D("73319.06"), usage)
    assert out["remaining_quantity"] == "0.000" and out["over_utilized"] is False
    cheese = percentage_utilization(D("61091.030"), D("750946.41"),
                                    {"issue": None, "boe_used_quantity": D("9504.000"), "boe_used_cif": D("25070.38")})
    assert cheese["remaining_quantity"] == "51587.030" and cheese["utilized_cif"] == "25070.38"



def _serializer_for(provenance):
    from types import SimpleNamespace
    from apps.license.api.serializers.incentive import LicenseItemPlanSerializer
    ser = LicenseItemPlanSerializer()
    obj = SimpleNamespace(allocation_provenance=provenance, planned_quantity=D("0"))
    return ser.get_percentage_target_qty(obj), ser.get_remaining_entitlement_qty(obj)


def test_serializer_target_and_remaining_follow_revised_target():
    pko = {"theoretical_target_qty": "40732.812", "adjusted_target_qty": "40741.000", "allocation_adjustment_qty": "8.188",
           "audit_remaining_quantity": "-8.188", "excess_other_item_quantity": "0"}
    cheese = {"theoretical_target_qty": "61099.218", "adjusted_target_qty": "61091.030", "allocation_adjustment_qty": "-8.188",
              "audit_remaining_quantity": "51595.218", "excess_other_item_quantity": "8.188"}
    assert _serializer_for(pko) == ("40741.000", "0.000")
    assert _serializer_for(cheese) == ("61091.030", "51587.030")


def test_serializer_legacy_provenance_without_adjustment_is_unchanged():
    legacy = {"theoretical_target_qty": "61099.218", "audit_remaining_quantity": "51595.218", "excess_other_item_quantity": "8.188"}
    assert _serializer_for(legacy) == ("61099.218", "51587.030")


def test_remaining_cif_is_zero_when_member_quantity_is_fully_used():
    pko = percentage_utilization(D("40741.000"), D("73319.06"), {"issue": None, "boe_used_quantity": D("40741.000"), "boe_used_cif": D("68600.32")})
    assert (pko["remaining_quantity"], pko["remaining_cif"]) == ("0.000", "0.00")
    cheese = percentage_utilization(D("61091.030"), D("750946.41"), {"issue": None, "boe_used_quantity": D("9504.000"), "boe_used_cif": D("25070.38")})
    assert cheese["remaining_cif"] == "725876.03"  # quantity remains: CIF residual kept
    over = percentage_utilization(D("100.000"), D("100.00"), {"issue": None, "boe_used_quantity": D("100.000"), "boe_used_cif": D("120.00")})
    assert over["remaining_cif"] == "-20.00"  # over-use stays visible


def _pko_olive(**over):
    """Licence 3411008076 (E126 50:50): PKO CIF is over its rate target while its quantity is still under target."""
    members = [
        {"percentage": D("50"), "configured_max_unit_price": D("1.70"), "member_sequence": 0,
         "actual_used_qty": D("388495.000"), "actual_used_cif": D("693702.76")},   # PKO
        {"percentage": D("50"), "configured_max_unit_price": D("5.17"), "member_sequence": 1,
         "actual_used_qty": D("124832.670"), "actual_used_cif": D("628051.53")},   # Olive (highest rate = balancing)
    ]
    return solve_balancing_price_group(
        base_qty=D("777589.140"), members=members, group_available_cif=D("1500000.00"),
        group_target_cif=D("2696035.65"), **over)


def test_cif_overuse_raises_the_target_to_actual_cif_plus_remaining_qty_at_rate_and_olive_funds_it():
    """Owner 2026-12-23: target CIF = actual CIF + remaining qty x rate; the group's total target CIF is unchanged."""
    pko, olive = _pko_olive()["members"]
    assert pko["percentage_target_qty"] == D("388794.570")
    assert pko["percentage_target_cif"] == D("694212.03")          # 693,702.76 + 299.570 x 1.70
    assert pko["audit_remaining_cif"] == D("509.27")
    assert (pko["remaining_qty"], pko["remaining_cif"]) == (D("299.570"), D("509.27"))
    assert olive["percentage_target_cif"] == D("2001823.62")        # 2,035,084.88 - 33,261.26
    assert pko["percentage_target_cif"] + olive["percentage_target_cif"] == D("2696035.65")
    assert pko["target_adjustment_qty"] == olive["target_adjustment_qty"] == 0   # quantity is not over target: no qty transfer


def test_cif_target_is_never_lowered_for_a_member_within_its_rate_target():
    members = [
        {"percentage": D("50"), "configured_max_unit_price": D("1.70"), "member_sequence": 0, "actual_used_qty": D("100"), "actual_used_cif": D("150")},
        {"percentage": D("50"), "configured_max_unit_price": D("5.17"), "member_sequence": 1, "actual_used_qty": D("0"), "actual_used_cif": D("0")},
    ]
    pko, olive = solve_balancing_price_group(base_qty=D("1000.000"), members=members, group_available_cif=D("5000"), group_target_cif=D("5000"))["members"]
    assert pko["percentage_target_cif"] == D("850.00")              # 500 x 1.70, unchanged
    assert olive["percentage_target_cif"] == D("4150.00")
