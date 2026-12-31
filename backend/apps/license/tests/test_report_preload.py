"""DEF-004: batched per-licence aggregates must equal the per-licence (unbatched) figures exactly."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.core.models import (
    CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemGroupModel, ItemNameModel, SionNormClassModel,
)
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.services.report_preload import preload_report_aggregates

GROUPS = [
    "BISCUIT 10% Restriction", "NAMKEEN 3% Restriction", "NAMKEEN 5% Restriction", "PICKLE 3% Restriction",
    "CONFECTIONERY 2% Restriction", "CONFECTIONERY 3% Restriction", "CONFECTIONERY 5% Restriction",
    "FOOD FLAVOUR", "MILK & MILK Product", "UNUSED GROUP",
]
ITEMS = [("JUICE", "FOOD FLAVOUR"), ("SWP", "MILK & MILK Product"), ("CHEESE", "MILK & MILK Product"),
         ("WPC", "MILK & MILK Product"), ("FOOD FLAVOUR BISCUITS", "FOOD FLAVOUR"),
         ("BISC ITEM", "BISCUIT 10% Restriction"), ("NAMKEEN A", "NAMKEEN 3% Restriction"),
         ("NAMKEEN B", "NAMKEEN 5% Restriction"), ("PICKLE A", "PICKLE 3% Restriction"),
         ("CONF A", "CONFECTIONERY 2% Restriction"), ("CONF B", "CONFECTIONERY 3% Restriction"),
         ("CONF C", "CONFECTIONERY 5% Restriction"), ("NO GROUP", None)]
NORMS = ["E1", "E5", "E126", "E132", None]


@pytest.fixture
def world(db):
    head = HeadSIONNormsModel.objects.create(name="PRELOAD head")
    norms = {n: SionNormClassModel.objects.create(head_norm=head, norm_class=n, is_active=True) for n in NORMS if n}
    # Some masters are seeded by data migrations (e.g. SWP), so get-or-create and set the group.
    groups = {g: ItemGroupModel.objects.get_or_create(name=g)[0] for g in GROUPS}
    items = {}
    for n, g in ITEMS:
        item, _ = ItemNameModel.objects.get_or_create(name=n)
        item.group = groups[g] if g else None
        item.save()
        items[n] = item
    company = CompanyModel.objects.create(iec="5222222222", name="Preload Co")
    hs = [HSCodeModel.objects.get_or_create(hs_code=f"1{i:07d}")[0] for i in range(3)]
    return norms, items, company, hs


def _licence(number, norm, world, salt):
    norms, items, company, hs = world
    lic = LicenseDetailsModel.objects.create(
        license_number=number, license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=300), exporter=company)
    LicenseExportItemModel.objects.create(
        license=lic, description="Exp", norm_class=norms.get(norm), cif_fc=Decimal("9000.00") + salt,
        cif_inr=Decimal("1.00"))
    names = [n for n, _ in ITEMS]
    for serial in range(1, 7):
        row = LicenseImportItemsModel.objects.create(
            license=lic, serial_number=serial, description=f"Imp {serial} {number}", hs_code=hs[serial % 3],
            quantity=Decimal("100.000") + salt + serial, available_quantity=Decimal("60.000") + serial,
            debited_value=Decimal("12.50") * serial, allotted_value=Decimal("7.25") * (serial % 3))
        # rows with two items exercise the M2M join multiplication in the grouped sums
        k = int(salt)
        row.items.add(items[names[(serial + k) % len(names)]], items[names[(serial * 2 + k) % len(names)]])
    return lic


@pytest.fixture
def licences(world):
    out = []
    for i, norm in enumerate(NORMS * 2):  # two of each norm class, plus norm-less
        out.append(_licence(f"PRE-{i:03d}", norm, world, Decimal(i)))
    out.append(LicenseDetailsModel.objects.create(  # no import or export rows at all
        license_number="PRE-EMPTY", license_date=date.today(), license_expiry_date=date.today() + timedelta(days=9),
        exporter=world[2]))
    return out


def _snapshot(lic):
    names = [n for n, _ in ITEMS] + ["NOT AN ITEM"]
    return {
        "per_cif": lic.get_per_cif(),
        "items": {n: lic.get_item_data(n) for n in names},
        "groups": {g: lic.get_item_group_data(g) for g in GROUPS + ["NOT A GROUP"]},
        "name_map": dict(lic._import_group_by_name_map),
        "biscuits": lic.cif_value_balance_biscuits,
    }


def _loaded(ids):
    qs = LicenseDetailsModel.objects.filter(id__in=ids).order_by("id").prefetch_related(
        "export_license", "export_license__norm_class")
    return list(qs)


@pytest.mark.django_db
def test_preloaded_figures_equal_the_unbatched_figures(licences):
    ids = [lic.id for lic in licences]
    baseline = {lic.id: _snapshot(lic) for lic in _loaded(ids)}

    preloaded = _loaded(ids)
    balances = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(ids)
    for lic in preloaded:
        lic._preloaded_balance_cif = balances.get(lic.id, Decimal("0"))
    preload_report_aggregates(preloaded)
    got = {lic.id: _snapshot(lic) for lic in preloaded}

    assert got == baseline
    # the data is rich enough to mean something: restriction figures are non-trivial
    assert any(s["per_cif"] for s in baseline.values())
    assert any(s["groups"]["BISCUIT 10% Restriction"]["quantity_sum"] for s in baseline.values())


@pytest.mark.django_db
def test_preload_costs_a_constant_number_of_queries_and_leaves_none_per_licence(licences):
    def run(subset):
        ids = [lic.id for lic in subset]
        objs = _loaded(ids)
        balances = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(ids)
        for lic in objs:
            lic._preloaded_balance_cif = balances.get(lic.id, Decimal("0"))
        with CaptureQueriesContext(connection) as load:
            preload_report_aggregates(objs)
        with CaptureQueriesContext(connection) as use:
            for lic in objs:
                _snapshot(lic)
        return len(load.captured_queries), len(use.captured_queries)

    small_load, small_use = run(licences[:3])
    big_load, big_use = run(licences)
    assert big_load == small_load <= 4
    assert small_use == big_use == 0
