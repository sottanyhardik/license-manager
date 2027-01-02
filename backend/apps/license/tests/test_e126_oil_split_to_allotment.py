"""E126 Olive Oil / PKO split: rule -> plan -> pivot -> allotment, end to end.

The rule mirrors the production E126 "VEG OIL" SPLIT_BY_PERCENT rule (DB rule 79):
an import item matching BOTH HSN/description 1509 AND 1513 is split 50/50 into
OLIVE OIL (5.50) and PALM KERNEL OIL (1.70).  Percentages are read from the
rule rows, never hard-coded in the assertions' expected shape beyond that
fixture.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.allotment.models import AllotmentModel
from apps.core.models import (
    CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemNameModel, SionNormClassModel,
)
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel,
    LicenseItemPlan, SionPlanningPercentageRow, SionPlanningRule,
)

pytestmark = pytest.mark.django_db

# Production expression of the E126 VEG OIL rule (1509 AND 1513 signals).
VEG_OIL_EXPRESSION = {"operator": "AND", "conditions": [
    {"operator": "OR", "conditions": [
        {"field": "HSN", "value": "1509", "comparator": "STARTS_WITH"},
        {"field": "PRODUCT_DESCRIPTION", "value": "1509", "comparator": "CONTAINS"}]},
    {"operator": "OR", "conditions": [
        {"field": "HSN", "value": "1513", "comparator": "STARTS_WITH"},
        {"field": "PRODUCT_DESCRIPTION", "value": "1513", "comparator": "CONTAINS"}]},
]}
DESCRIPTION = "Relevant Fats and Oils Olive Oil (HS Code 1509 / 1510) Palm Based Oil (HS Code 1511 / 1513)"


@pytest.fixture
def e126(db):
    head = HeadSIONNormsModel.objects.create(name="E126 split e2e")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="E126", is_active=True)
    company = CompanyModel.objects.create(iec="E126SPL001", name="E126 Split Co")
    olive = ItemNameModel.objects.create(name="OLIVE OIL E126E2E", is_active=True, sion_norm_class=sion)
    pko = ItemNameModel.objects.create(name="PALM KERNEL OIL E126E2E", is_active=True, sion_norm_class=sion)
    rule = SionPlanningRule.objects.create(
        sion=sion, name="VEG OIL", expression=VEG_OIL_EXPRESSION, max_unit_price=Decimal("5.00"),
        unit="KG", priority=2, is_active=True, strategy="SPLIT_BY_PERCENT",
    )
    SionPlanningPercentageRow.objects.create(
        rule=rule, import_item=olive, percentage=Decimal("50"), unit_price=Decimal("5.50"), priority=0)
    SionPlanningPercentageRow.objects.create(
        rule=rule, import_item=pko, percentage=Decimal("50"), unit_price=Decimal("1.70"), priority=0)
    user = get_user_model().objects.create_user(username="e126-e2e", password="RoleP@ssw0rd123")
    for role in ("LICENSE_MANAGER", "ALLOTMENT_MANAGER"):
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return {"sion": sion, "company": company, "olive": olive, "pko": pko, "rule": rule, "client": client}


def make_license(ctx, number, qty, cif="1000000", hsn="15132110"):
    lic = LicenseDetailsModel.objects.create(
        exporter=ctx["company"], license_number=number, license_date=date.today(),
        license_expiry_date=date.today() + timedelta(days=90))
    LicenseExportItemModel.objects.create(license=lic, norm_class=ctx["sion"], cif_fc=Decimal(cif))
    hs = HSCodeModel.objects.get_or_create(hs_code=hsn, defaults={"product_description": "oil", "unit": "KG"})[0]
    item = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, hs_code=hs, description=DESCRIPTION, unit="KG",
        quantity=Decimal(qty), available_quantity=Decimal(qty))
    return lic, item


def auto_plan(ctx, lic):
    resp = ctx["client"].post(f"/api/licenses/{lic.pk}/auto-plan/", {"force": True}, format="json")
    assert resp.status_code == 200, resp.data
    return list(LicenseItemPlan.objects.filter(license=lic, is_active=True))


@pytest.mark.parametrize("qty", ["10000.000", "10000.001", "333.333", "1.000"])
def test_split_follows_rule_percentages_and_reconciles(e126, qty):
    lic, item = make_license(e126, f"E126-E2E-{qty}", qty)
    plans = auto_plan(e126, lic)
    by_item = {p.item_name_id: p for p in plans}
    assert set(by_item) == {e126["olive"].id, e126["pko"].id}, "exactly one row per output item"
    olive, pko = by_item[e126["olive"].id], by_item[e126["pko"].id]
    total = Decimal(qty)
    assert olive.planned_quantity + pko.planned_quantity == total, "no quantity lost or duplicated"
    assert abs(olive.planned_quantity - pko.planned_quantity) <= Decimal("0.001")  # 50/50, 3dp remainder
    assert (olive.unit_price, pko.unit_price) == (Decimal("5.50"), Decimal("1.70"))
    assert olive.planned_cif_fc == (olive.planned_quantity * Decimal("5.50")).quantize(Decimal("0.01"))
    assert pko.planned_cif_fc == (pko.planned_quantity * Decimal("1.70")).quantize(Decimal("0.01"))
    assert olive.planning_rule_id == pko.planning_rule_id == e126["rule"].id
    assert olive.import_item_id == pko.import_item_id == item.id


def test_replanning_does_not_duplicate_planned_items(e126):
    lic, _ = make_license(e126, "E126-E2E-REPLAN", "5000")
    first = {(p.item_name_id, p.planned_quantity) for p in auto_plan(e126, lic)}
    second = auto_plan(e126, lic)
    assert len(second) == 2 and {(p.item_name_id, p.planned_quantity) for p in second} == first


def test_rule_percentage_change_replans_to_new_split(e126):
    lic, _ = make_license(e126, "E126-E2E-RULECHG", "10000")
    auto_plan(e126, lic)
    SionPlanningPercentageRow.objects.filter(rule=e126["rule"], import_item=e126["olive"]).update(percentage=Decimal("70"))
    SionPlanningPercentageRow.objects.filter(rule=e126["rule"], import_item=e126["pko"]).update(percentage=Decimal("30"))
    by_item = {p.item_name_id: p.planned_quantity for p in auto_plan(e126, lic)}
    assert by_item == {e126["olive"].id: Decimal("7000.000"), e126["pko"].id: Decimal("3000.000")}


def test_zero_quantity_source_plans_nothing_for_the_split(e126):
    lic, _ = make_license(e126, "E126-E2E-ZERO", "0")
    assert all(p.planned_quantity == 0 for p in auto_plan(e126, lic))


def test_non_oil_item_is_not_split(e126):
    lic, _ = make_license(e126, "E126-E2E-NOOIL", "1000", hsn="70109000")
    lic.import_license.update(description="Glass Bottles")
    assert auto_plan(e126, lic) == []


def test_allotment_lists_each_planned_item_with_its_plan_quantity_only_once(e126, monkeypatch):
    monkeypatch.setattr(
        "apps.license.services.condition_pool.available_value_bulk_map",
        lambda items, **_kw: {i.id: Decimal("1000000.00") for i in items})
    lic, item = make_license(e126, "E126-E2E-ALLOT", "10000")
    plans = {p.item_name_id: p for p in auto_plan(e126, lic)}
    allotment = AllotmentModel.objects.create(company=CompanyModel.objects.create(iec="E126ALLOT1", name="Buyer"))
    url = f"/api/allotment-actions/{allotment.id}/available-licenses/"

    both = e126["client"].get(url, {"debit_based_on": "plan", "license_number": lic.license_number})
    assert both.status_code == 200, both.data
    rows = {r["planning_target_item_id"]: r for r in both.data["available_items"]}
    assert set(rows) == {e126["olive"].id, e126["pko"].id}, "both planned items selectable, not merged"
    for item_id, row in rows.items():
        # Plan quantity shown as-is: 5000, not 5000*50% again, and not the parent's 10000.
        assert Decimal(row["available_quantity"]) == plans[item_id].planned_quantity == Decimal("5000.000")

    for key in ("olive", "pko"):
        only = e126["client"].get(url, {
            "debit_based_on": "plan", "license_number": lic.license_number,
            "planned_item_names": str(e126[key].id)})
        assert {r["planning_target_item_id"] for r in only.data["available_items"]} == {e126[key].id}


def test_item_pivot_reports_the_same_planned_rows(e126):
    lic, _ = make_license(e126, "E126-E2E-PIVOT", "10000")
    plans = {p.item_name_id: p for p in auto_plan(e126, lic)}
    resp = e126["client"].get("/api/reports/item-pivot/", {"sion_norm": "E126", "license_numbers": lic.license_number})
    assert resp.status_code == 200
    items = [i for g in resp.json()["groups"] for l in g["licenses"] for i in l["items"].values()]
    planned = {i["canonical_item_id"]: Decimal(i["plan_qty"]) for i in items if i.get("canonical_item_id")}
    for item_id, plan in plans.items():
        assert planned.get(item_id) == plan.planned_quantity, "pivot must show the planner's own rows"
    cells = {i["canonical_item_id"]: i for i in items if i.get("canonical_item_id") in plans}
    assert {c["planning_rule_name"] for c in cells.values()} == {"VEG OIL"}
    # Each output's entitlement is its own 50%; together they reconcile to the source quantity.
    assert sum(Decimal(c["total_qty"]) for c in cells.values()) == Decimal("10000.000")
    assert all(Decimal(c["percentage_target_qty"]) == Decimal("5000.000") for c in cells.values())


def test_pivot_registers_a_column_for_every_planned_cell(e126):
    """Regression: the column list used a stale key, so a planned cell could have no column."""
    lic, _ = make_license(e126, "E126-E2E-COLS", "10000")
    other = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=2, hs_code=HSCodeModel.objects.get_or_create(
            hs_code="08029900", defaults={"product_description": "nuts", "unit": "KG"})[0],
        description="Food Flavour 0802", unit="KG", quantity=Decimal("500"), available_quantity=Decimal("500"))
    auto_plan(e126, lic)
    body = e126["client"].get("/api/reports/item-pivot/", {"sion_norm": "E126", "license_numbers": lic.license_number}).json()
    for g in body["groups"]:
        cells = {k for l in g["licenses"] for k in l["items"]}
        assert cells <= {c["key"] for c in g["item_groups"]}


# ── Debit-aware scenarios (1,000 kg, 50/50) ───────────────────────────────────
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT


def debit(ctx, item, target, qty, number):
    boe = BillOfEntryModel.objects.create(
        company=ctx["company"], bill_of_entry_number=number, bill_of_entry_date=date.today(),
        exchange_rate=Decimal("1"), planning_target_item=target, planning_mapping_status="MAPPED_EXPLICIT", planning_mapping_source="USER_SELECTED")
    RowDetails.objects.create(
        bill_of_entry=boe, sr_number=item, transaction_type=DEBIT, qty=Decimal(qty),
        cif_fc=Decimal(qty) * 2, cif_inr=Decimal(qty) * 2  )
    item.refresh_from_db()


def pivot_cells(ctx, lic):
    body = ctx["client"].get("/api/reports/item-pivot/", {"sion_norm": ctx["sion"].norm_class, "license_numbers": lic.license_number}).json()
    cells = {i["canonical_item_id"]: i for g in body["groups"] for l in g["licenses"] for i in l["items"].values()}
    return cells.get(ctx["pko"].id), cells[ctx["olive"].id]


def scenario(ctx, number, pko_debit, olive_debit):
    lic, item = make_license(ctx, number, "1000")
    if pko_debit:
        debit(ctx, item, ctx["pko"], pko_debit, number + "-P")
    if olive_debit:
        debit(ctx, item, ctx["olive"], olive_debit, number + "-O")
    auto_plan(ctx, lic)
    return lic, *pivot_cells(ctx, lic)


def figures(c):
    return {k: Decimal(c[k]) for k in ("percentage_target_qty", "debited_qty", "adjusted_total_qty", "balance_qty", "plan_qty")}


def test_scenario_a_pko_fully_debited_olive_stays_available(e126):
    lic, pko, olive = scenario(e126, "SC-A", "500", "0")
    assert pko is not None, "a fully debited PKO must still be shown"
    assert (figures(pko)["percentage_target_qty"], figures(pko)["debited_qty"], figures(pko)["balance_qty"]) == (500, 500, 0)
    assert figures(olive)["balance_qty"] == figures(olive)["plan_qty"] == 500
    assert not LicenseItemPlan.objects.filter(license=lic, item_name=e126["pko"], planned_quantity__gt=0).exists()


def test_scenario_b_excess_pko_is_reallocated_against_olive_when_rule_allows(e126):
    lic, pko, olive = scenario(e126, "SC-B", "650", "0")
    assert (figures(pko)["debited_qty"], figures(pko)["adjusted_total_qty"], figures(pko)["balance_qty"]) == (650, 650, 0)
    assert Decimal(pko["own_excess_qty"]) == 150
    assert (figures(olive)["adjusted_total_qty"], figures(olive)["balance_qty"], figures(olive)["plan_qty"]) == (350, 350, 350)
    assert Decimal(olive["excess_other_item_qty"]) == 150 and Decimal(olive["debited_qty"]) == 0
    # Reallocation is a planning move: no licence quantity is created or debited.
    assert figures(pko)["adjusted_total_qty"] + figures(olive)["adjusted_total_qty"] == 1000


def test_scenario_b_unapproved_rule_reports_exception_and_does_not_touch_olive(e126):
    SionPlanningRule.objects.filter(pk=e126["rule"].pk).update(allow_excess_reallocation=False)
    lic, pko, olive = scenario(e126, "SC-B2", "650", "0")
    assert Decimal(pko["own_excess_qty"]) == 150 and pko["is_over_utilized"] is True
    assert figures(olive)["adjusted_total_qty"] == figures(olive)["balance_qty"] == 500


def test_solver_flags_excess_beyond_the_sibling_balance():
    from apps.license.services.percentage_group_solver import solve_balancing_price_group

    def member(pct, price, used, seq):
        return {"row": seq, "percentage": pct, "configured_max_unit_price": price, "actual_used_qty": used, "member_sequence": seq}

    out = solve_balancing_price_group(
        base_qty=1000, group_available_cif=10**6, group_available_qty=350,
        members=[member(50, "5.5", 0, 0), member(50, "1.7", 650, 1)])  # PKO over by 150
    olive, pko = out["members"]
    assert olive["excess_other_item_qty"] == 150 and olive["remaining_qty"] == 350
    out = solve_balancing_price_group(
        base_qty=1000, group_available_cif=10**6, group_available_qty=0,
        members=[member(50, "5.5", 400, 0), member(50, "1.7", 650, 1)])  # only 100 of Olive left to absorb 150
    olive, pko = out["members"]
    assert olive["excess_other_item_qty"] == 100 and olive["remaining_qty"] == 0
    assert pko["own_excess_qty"] == 50, "the unabsorbed 50 KG stays on PKO as an exception"


def test_scenario_c_partial_debits_leave_both_available(e126):
    lic, pko, olive = scenario(e126, "SC-C", "300", "100")
    assert (figures(pko)["balance_qty"], figures(pko)["plan_qty"]) == (200, 200)
    assert (figures(olive)["balance_qty"], figures(olive)["plan_qty"]) == (400, 400)


def test_replanning_with_debits_is_idempotent(e126):
    lic, _, _ = scenario(e126, "SC-IDEM", "650", "0")
    first = sorted((p.item_name_id, p.planned_quantity, p.planned_cif_fc) for p in LicenseItemPlan.objects.filter(license=lic, is_active=True))
    for _ in range(2):
        auto_plan(e126, lic)
    assert sorted((p.item_name_id, p.planned_quantity, p.planned_cif_fc) for p in LicenseItemPlan.objects.filter(license=lic, is_active=True)) == first


@pytest.mark.parametrize("pko_d,olive_d,expected", [
    ("300", "100", {"pko": "200.000", "olive": "400.000"}),
    ("650", "0", {"olive": "350.000"}),   # PKO consumed: must not be offered
    ("500", "0", {"olive": "500.000"}),
])
def test_allotment_offers_exactly_the_pivot_balances(e126, monkeypatch, pko_d, olive_d, expected):
    monkeypatch.setattr(
        "apps.license.services.condition_pool.available_value_bulk_map",
        lambda items, **_kw: {i.id: Decimal("1000000.00") for i in items})
    lic, pko, olive = scenario(e126, f"AL-{pko_d}-{olive_d}", pko_d, olive_d)
    allotment = AllotmentModel.objects.create(company=CompanyModel.objects.create(iec="E126ALLOT2", name="Buyer 2"))
    resp = e126["client"].get(f"/api/allotment-actions/{allotment.id}/available-licenses/",
                              {"debit_based_on": "plan", "license_number": lic.license_number})
    offered = {r["planning_target_item_id"]: Decimal(r["available_quantity"]) for r in resp.data["available_items"]}
    ids = {"pko": e126["pko"].id, "olive": e126["olive"].id}
    assert offered == {ids[k]: Decimal(v) for k, v in expected.items()}
    for key, cell in (("pko", pko), ("olive", olive)):
        if key in expected:
            assert Decimal(cell["balance_qty"]) == offered[ids[key]], "pivot and allotment must agree"


# ── E132: PKO 40% / CHEESE 60% uses the same generic split engine ─────────────
@pytest.fixture
def e132(db, e126):
    head = HeadSIONNormsModel.objects.create(name="E132 split e2e")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="E132", is_active=True)
    pko = ItemNameModel.objects.get_or_create(name="PALM KERNEL OIL")[0]   # real item names, as in production
    cheese = ItemNameModel.objects.get_or_create(name="CHEESE")[0]
    ItemNameModel.objects.filter(pk__in=[pko.pk, cheese.pk]).update(sion_norm_class=sion)
    rule = SionPlanningRule.objects.create(
        sion=sion, name="VEG OIL", expression=VEG_OIL_EXPRESSION, max_unit_price=Decimal("5.00"),
        unit="KG", priority=2, is_active=True, strategy="SPLIT_BY_PERCENT")
    SionPlanningPercentageRow.objects.create(rule=rule, import_item=pko, percentage=Decimal("40"), unit_price=Decimal("1.80"), priority=0)
    SionPlanningPercentageRow.objects.create(rule=rule, import_item=cheese, percentage=Decimal("60"), unit_price=Decimal("5.50"), priority=1)
    return {**e126, "sion": sion, "pko": pko, "olive": cheese, "rule": rule}


def test_e132_pko_and_cheese_are_separate_and_reconcile(e132):
    lic, _ = make_license(e132, "E132-E2E-1", "1000")
    plans = {p.item_name_id: p for p in auto_plan(e132, lic)}
    assert plans[e132["pko"].id].planned_quantity == 400 and plans[e132["olive"].id].planned_quantity == 600
    body = e132["client"].get("/api/reports/item-pivot/", {"sion_norm": "E132", "license_numbers": lic.license_number}).json()
    cells = {i["canonical_item_id"]: i for g in body["groups"] for l in g["licenses"] for i in l["items"].values()}
    assert Decimal(cells[e132["pko"].id]["plan_qty"]) == 400 and Decimal(cells[e132["olive"].id]["plan_qty"]) == 600


def test_e132_excess_pko_debit_moves_against_cheese(e132):
    lic, item = make_license(e132, "E132-E2E-2", "1000")
    debit(e132, item, e132["pko"], "500", "E132-2-P")  # PKO share is 400 -> 100 excess
    auto_plan(e132, lic)
    pko, cheese = pivot_cells(e132, lic)
    assert (Decimal(pko["own_excess_qty"]), Decimal(pko["balance_qty"])) == (100, 0)
    assert (Decimal(cheese["adjusted_total_qty"]), Decimal(cheese["balance_qty"]), Decimal(cheese["plan_qty"])) == (500, 500, 500)


def test_shortage_clears_a_stored_plan_that_exceeds_the_live_balance(e126):
    lic, _ = make_license(e126, "E126-E2E-SHORT", "10000")
    assert auto_plan(e126, lic)
    LicenseExportItemModel.objects.filter(license=lic).update(cif_fc=Decimal("5"))  # balance collapses
    assert auto_plan(e126, lic) == [], "stale over-balance plan must not survive a SHORTAGE re-plan"


@pytest.mark.parametrize("pko_d,olive_d,pko_expect,olive_expect", [
    ("0", "0", ("0.000", "Partial"), ("0.000", "Partial")),
    ("500", "0", ("0.000", "Complete"), ("0.000", "Partial")),
    ("650", "0", ("150.000", "Complete"), ("-150.000", "Partial")),
    ("300", "100", ("0.000", "Partial"), ("0.000", "Partial")),
])
def test_pivot_reallocated_and_status_columns(e126, pko_d, olive_d, pko_expect, olive_expect):
    lic, pko, olive = scenario(e126, f"ST-{pko_d}-{olive_d}", pko_d, olive_d)
    for cell, (realloc, status) in ((pko, pko_expect), (olive, olive_expect)):
        assert (Decimal(cell["reallocated_qty"]), cell["split_status"]) == (Decimal(realloc), status)


def test_pivot_status_is_exception_when_reallocation_is_not_allowed(e126):
    SionPlanningRule.objects.filter(pk=e126["rule"].pk).update(allow_excess_reallocation=False)
    lic, pko, olive = scenario(e126, "ST-EXC", "650", "0")
    assert pko["split_status"] == "Exception"
    assert pko["split_status"] == "Exception" and olive["split_status"] == "Partial"


def drill(ctx, cell, **params):
    ids = ",".join(str(s["import_item_id"]) for s in cell["source_items"])
    resp = ctx["client"].get("/api/item-pivot/debits/", {"import_item_ids": ids, **params})
    assert resp.status_code == 200, resp.content
    return resp.json()


def test_boe_drilldown_lists_the_debits_behind_each_split_cell(e126):
    lic, item = make_license(e126, "DD-1", "1000")
    debit(e126, item, e126["pko"], "400", "DD-1-P1")
    debit(e126, item, e126["pko"], "250", "DD-1-P2")
    debit(e126, item, e126["olive"], "100", "DD-1-O")
    auto_plan(e126, lic)
    pko, olive = pivot_cells(e126, lic)
    mine = drill(e126, pko, target_item_id=e126["pko"].id)
    assert [r["bill_of_entry_number"] for r in mine["rows"]] == ["DD-1-P1", "DD-1-P2"]
    assert Decimal(mine["total_qty"]) == Decimal(pko["debited_qty"]) == 650
    assert {r["planning_target"] for r in mine["rows"]} == {e126["pko"].name}
    assert [Decimal(r["unit_price"]) for r in mine["rows"]] == [Decimal("2.0000")] * 2, "actual CIF/qty, as recorded"
    assert Decimal(drill(e126, olive, target_item_id=e126["olive"].id)["total_qty"]) == 100
    assert drill(e126, pko)["count"] == 3, "without a target every debit of the source row is listed"


def test_drilldown_rejects_bad_input(e126):
    assert e126["client"].get("/api/item-pivot/debits/").status_code == 400
    assert e126["client"].get("/api/item-pivot/debits/", {"import_item_ids": "x"}).status_code == 400


def test_both_oils_fully_debited_still_shows_the_debits(e126):
    lic, item = make_license(e126, "DD-2", "1000")
    debit(e126, item, e126["pko"], "500", "DD-2-P")
    debit(e126, item, e126["olive"], "500", "DD-2-O")
    assert auto_plan(e126, lic) == []
    body = e126["client"].get("/api/reports/item-pivot/", {"sion_norm": "E126", "license_numbers": lic.license_number}).json()
    items = [i for g in body["groups"] for l in g["licenses"] for i in l["items"].values()]
    by_name = {i["item_name"]: i for i in items}
    assert {(Decimal(c["total_qty"]), Decimal(c["debited_qty"]), Decimal(c["balance_qty"]), c["split_status"]) for c in by_name.values()} == {(500, 500, 0, "Complete")}
    assert set(by_name) == {e126["pko"].name, e126["olive"].name}


def test_pko_split_member_is_shown_as_palm_kernel_oil_column(e126):
    pko, _ = ItemNameModel.objects.get_or_create(name="PALM KERNEL OIL")
    ItemNameModel.objects.filter(pk=pko.pk).update(sion_norm_class=e126["sion"])
    SionPlanningPercentageRow.objects.filter(rule=e126["rule"], import_item=e126["pko"]).update(import_item=pko)
    e126["pko"] = pko
    lic, _ = make_license(e126, "PKO-COL", "1000")
    auto_plan(e126, lic)
    body = e126["client"].get("/api/reports/item-pivot/", {"sion_norm": "E126", "license_numbers": lic.license_number}).json()
    cols = {c["key"] for g in body["groups"] for c in g["item_groups"]}
    assert "PALM KERNEL OIL:E126" in cols and "PKO:E126" not in cols
    cell = next(i for g in body["groups"] for l in g["licenses"] for k, i in l["items"].items() if k == "PALM KERNEL OIL:E126")
    assert (Decimal(cell["percentage_target_qty"]), Decimal(cell["plan_qty"])) == (500, 500)


def test_e126_columns_follow_the_configured_sequence(e126):
    from apps.license.services.pivot_rule_engine import pivot_category_sort_key

    order = ["YEAST", "FOOD FLAVOUR", "PALM KERNEL OIL", "OLIVE OIL", "ALUMINIUM FOIL"]
    shuffled = ["OLIVE OIL", "ALUMINIUM FOIL", "PALM KERNEL OIL", "SANITATION", "FOOD FLAVOUR", "YEAST"]
    assert sorted(shuffled, key=lambda c: pivot_category_sort_key(c, "E126"))[:5] == order


# ── BOE/allotment text decides the split member (owner rule) ──────────────────
def unmapped_boe(ctx, item, product_name, qty, number, price="1.9"):
    boe = BillOfEntryModel.objects.create(
        company=ctx["company"], bill_of_entry_number=number, bill_of_entry_date=date.today(),
        exchange_rate=Decimal("1"), product_name=product_name)  # no planning target chosen
    RowDetails.objects.create(
        bill_of_entry=boe, sr_number=item, transaction_type=DEBIT, qty=Decimal(qty),
        cif_fc=Decimal(qty) * Decimal(price), cif_inr=Decimal(qty) * Decimal(price))
    item.refresh_from_db()


@pytest.mark.parametrize("text,expected", [
    ("PALM KERNEL OIL", "pko"), ("crude palm kernel oil", "pko"), ("PKO", "pko"), ("CRUDE", "pko"),
    ("OLIVE OIL", "olive"), ("extra virgin olive oil", "olive"),
    ("SUNFLOWER OIL", "olive"),  # not PKO -> the "Olive Oil and other" member
    ("", None), ("PKO and OLIVE OIL blend", None),
])
def test_text_match_picks_exactly_one_member(text, expected):
    from apps.license.services.planning_actual_target_mapping import infer_target_from_text

    members = {1: "PALM KERNEL OIL", 2: "OLIVE OIL"}
    assert infer_target_from_text(text, members) == {"pko": 1, "olive": 2, None: None}[expected]


def test_unmapped_boes_are_attributed_by_their_product_text_in_plan_and_pivot(e126):
    lic, item = make_license(e126, "TXT-1", "1000")
    unmapped_boe(e126, item, "CRUDE PALM KERNEL OIL", "650", "TXT-P")   # 1.90/kg: above the 1.80 plan price
    unmapped_boe(e126, item, "OLIVE OIL", "100", "TXT-O", price="5.2")
    unmapped_boe(e126, item, "SUNFLOWER OIL", "50", "TXT-S")           # not PKO: counts as Olive Oil and other
    plans = {p.item_name_id: p for p in auto_plan(e126, lic)}
    pko, olive = pivot_cells(e126, lic)
    assert (Decimal(pko["debited_qty"]), Decimal(olive["debited_qty"])) == (650, 150)
    assert Decimal(pko["boe_used_cif"]) == Decimal("1235.00"), "actual CIF as recorded, not capped at 1.80/kg"
    assert (Decimal(pko["own_excess_qty"]), Decimal(pko["balance_qty"])) == (150, 0)
    # 1000 - 650 - 150 (olive + sunflower) leaves 200 on the source, all of it Olive's to plan
    assert plans[e126["olive"].id].planned_quantity == Decimal("200.000")
    assert plans[e126["olive"].id].unit_price <= Decimal("5.50")


def test_drilldown_lists_unmapped_boes_matched_by_product_text(e126):
    lic, item = make_license(e126, "TXT-DD", "1000")
    unmapped_boe(e126, item, "CRUDE PALM KERNEL OIL", "650", "TXT-DD-P")
    unmapped_boe(e126, item, "OLIVE OIL", "100", "TXT-DD-O", price="5.2")
    auto_plan(e126, lic)
    pko, olive = pivot_cells(e126, lic)
    rows = drill(e126, pko, target_item_id=e126["pko"].id)
    assert [(r["bill_of_entry_number"], r["matched_by"]) for r in rows["rows"]] == [("TXT-DD-P", "product text")]
    assert Decimal(rows["total_qty"]) == Decimal(pko["debited_qty"]) == 650
    assert Decimal(drill(e126, olive, target_item_id=e126["olive"].id)["total_qty"]) == 100


def test_pivot_reallocates_a_new_debit_immediately_without_a_replan(e126):
    lic, item = make_license(e126, "LIVE-1", "1000")
    auto_plan(e126, lic)                                            # plan made BEFORE the debit exists
    unmapped_boe(e126, item, "CRUDE PALM KERNEL OIL", "650", "LIVE-P")
    pko, olive = pivot_cells(e126, lic)                             # no re-plan
    assert (Decimal(pko["adjusted_total_qty"]), Decimal(pko["balance_qty"]), pko["split_status"]) == (650, 0, "Complete")
    assert (Decimal(olive["adjusted_total_qty"]), Decimal(olive["balance_qty"])) == (350, 350)
    assert Decimal(pko["adjusted_total_qty"]) + Decimal(olive["adjusted_total_qty"]) == 1000


def test_debits_on_a_grouped_source_row_are_counted_once(e126):
    """Regression: a plan group covers several physical rows; rows other than the representative were
    re-counted through synthetic cells, doubling PKO / Olive debits."""
    lic, item1 = make_license(e126, "GRP-1", "600")
    item2 = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=5, hs_code=item1.hs_code, description=item1.description, unit="KG",
        quantity=Decimal("400"), available_quantity=Decimal("400"))
    unmapped_boe(e126, item2, "PALM KERNEL OIL", "300", "GRP-P")
    unmapped_boe(e126, item2, "OLIVE OIL", "100", "GRP-O", price="5.2")
    auto_plan(e126, lic)
    pko, olive = pivot_cells(e126, lic)
    assert (Decimal(pko["debited_qty"]), Decimal(olive["debited_qty"])) == (300, 100)
    assert Decimal(pko["balance_qty"]) + Decimal(olive["balance_qty"]) == 1000 - 400
    assert Decimal(pko["total_qty"]) + Decimal(olive["total_qty"]) == 1000


def test_e132_text_attribution_pko_cheese_and_rest(e132):
    lic, item = make_license(e132, "E132-TXT", "1000")            # PKO 40% = 400, Cheese and rest 60% = 600
    unmapped_boe(e132, item, "CRUDE PALM KERNEL OIL", "500", "E132-P")   # 100 over its share
    unmapped_boe(e132, item, "CHEESE", "200", "E132-C", price="5")
    unmapped_boe(e132, item, "BUTTER / EDIBLE FAT", "100", "E132-R", price="4")  # not PKO -> "rest" member
    unmapped_boe(e132, item, "", "10", "E132-N")                   # no text: stays unattributed
    unmapped_boe(e132, item, "PKO AND CHEESE BLEND", "20", "E132-A")  # names both: ambiguous, stays unattributed
    auto_plan(e132, lic)
    pko, cheese = pivot_cells(e132, lic)
    assert (Decimal(pko["debited_qty"]), Decimal(cheese["debited_qty"])) == (500, 300)
    assert (Decimal(pko["adjusted_total_qty"]), Decimal(cheese["adjusted_total_qty"])) == (500, 500)   # 100 moved
    assert (Decimal(pko["balance_qty"]), pko["split_status"]) == (0, "Complete")
    assert Decimal(cheese["balance_qty"]) == 200   # 500 adjusted - 300 debited (the 30 unattributed kg are not guessed)


def test_duplicate_debit_rows_are_not_double_counted_by_the_drilldown(e132):
    lic, item = make_license(e132, "E132-DUP", "1000")
    unmapped_boe(e132, item, "PALM KERNEL OIL", "100", "E132-D1")
    pko, _ = pivot_cells(e132, lic)
    rows = drill(e132, pko, target_item_id=e132["pko"].id)["rows"]
    assert len(rows) == 1 and Decimal(rows[0]["qty"]) == Decimal(pko["debited_qty"]) == 100
