from decimal import Decimal, ROUND_HALF_UP
from apps.core.constants import NULL_BALANCE_THRESHOLD

from django.apps import apps
from django.db.models import Sum, Q

from apps.core.constants import DEBIT, DEC_0
from apps.core.utils.decimal_utils import round_decimal, to_decimal, to_float


def _get_aggregated_values(instance):
    """
    Compute item-level debit/allotment aggregations.

    item_details (RowDetails):
      `debited_value` (CIF) sums EVERY DEBIT row, hidden BOEs included —
      unchanged (CIF is outside the proposed A-2 scope).
      `debited_qty` (quantity) excludes GENUINELY hidden BOEs exactly as the
      Balance Engine does (`ItemBalanceCalculator.calculate_available_
      quantity[_for_items]` via `exclude_hidden`).  BUSINESS-RULE CHANGE,
      A-2 option (i): APPROVED by the owner 2026-11-17 (doc 11 §9): before this, the stored
      quantity still subtracted hidden-BOE debits the engine ignores (Q-1).
      When the caller has prefetched 'item_details' the sums come from the
      cache, and the hidden set from `genuinely_hidden_boe_ids` (the
      documented Python-side sibling of `annotate_and_exclude_hidden`, one
      or two queries, zero when no row has a BOE); otherwise both are SQL
      aggregates.  The two paths give identical results.

    Quantity and CIF terms are Decimal (no float). CIF is quantized to 2 dp
    HALF_UP only at the edge (`calculate_*_value`). BUSINESS-RULE CHANGE
    (owner-requested 2026-12-28): CIF was float arithmetic + binary round().

    allotment_details (AllotmentItems):
      `allotted_qty`/`allotted_value` (AT + AR, outstanding-only) are
      computed via `LicenseBalanceCalculator.get_outstanding_allotment_totals`
      — the SAME Balance Engine query (release rule:
      `_allotment_release_condition`) the Financial/Customs Ledgers and Item
      Summary use, so this stored-field writer can never structurally drift
      from them. `aro_qty`/`aro_value` are always 0 (owner DEC-01 A,
      2026-11-20: AR is counted once, under allotted).
    """
    from apps.bill_of_entry.models import genuinely_hidden_boe_ids
    from apps.license.services.balance_calculator import (
        ItemBalanceCalculator,
        LicenseBalanceCalculator,
        exclude_hidden,
    )

    prefetch_cache = getattr(instance, '_prefetched_objects_cache', {})

    # ------------------------------------------------------------------ #
    # item_details (RowDetails): debited rows only                        #
    # ------------------------------------------------------------------ #
    if 'item_details' in prefetch_cache:
        debit_rows = [r for r in prefetch_cache['item_details'] if r.transaction_type == DEBIT]
        debited_value = sum((to_decimal(r.cif_fc, DEC_0) for r in debit_rows), DEC_0)
        boe_ids = {r.bill_of_entry_id for r in debit_rows if r.bill_of_entry_id}
        hidden_ids = genuinely_hidden_boe_ids(boe_ids) if boe_ids else set()
        debited_qty = sum(
            (to_decimal(r.qty, DEC_0) for r in debit_rows if r.bill_of_entry_id not in hidden_ids),
            DEC_0,
        )
    else:
        item_agg = instance.item_details.aggregate(
            debited_value=Sum('cif_fc', filter=Q(transaction_type=DEBIT))
        )
        debited_value = to_decimal(item_agg['debited_value'], DEC_0)
        debited_qty = to_decimal(
            exclude_hidden(instance.item_details.filter(transaction_type=DEBIT)).aggregate(
                total=Sum('qty')
            )['total'],
            DEC_0,
        )

    # ------------------------------------------------------------------ #
    # allotment_details (AllotmentItems): AT **and** ARO (`AR`) outstanding
    # (BOE-link-excluded) both come from the shared Balance Engine helper
    # (owner DEC-01 A, 2026-11-20). The former local ARO fold-in filtered
    # `type='ARO'` on a 2-char field and never matched (SAT-DEF-001); it is
    # removed so AR is counted exactly once, under "allotted". `aro_*` keys
    # stay (0) for callers that read them.
    # ------------------------------------------------------------------ #
    allotted_qty, allotted_value = LicenseBalanceCalculator.get_outstanding_allotment_totals(instance)
    direct_sale_qty = ItemBalanceCalculator.calculate_direct_sale_quantity(instance)

    return {
        'debited_qty': debited_qty,
        'debited_value': debited_value,
        'aro_qty': DEC_0,
        'aro_value': DEC_0,
        'allotted_qty': to_decimal(allotted_qty, DEC_0),
        'allotted_value': to_decimal(allotted_value, DEC_0),
        'direct_sale_qty': to_decimal(direct_sale_qty, DEC_0),
    }


def calculate_available_quantity(instance, agg_values=None):
    """
    Available Quantity = current stored licence item quantity − Debited
    (hidden BOEs excluded, as the Balance Engine) − Outstanding (unlinked)
    Allotted, and direct SALE quantity (a SALE with no BOE), floored at 0 and
    quantized to 3 dp (D-F, owner 2026-11-20 — the whole-unit floor is removed). A
    BOE-linked sale is excluded because its BOE is already the physical
    debit. Decimal arithmetic throughout.

    Always uses `instance.quantity` (the current, possibly-amended licence
    item quantity) — NEVER `instance.old_quantity`. A prior restricted-item/
    notification-019-2015 branch substituted `old_quantity` (a frozen,
    pre-amendment snapshot) as the ceiling here, which silently reintroduced
    the item's ORIGINAL quantity after a licence amendment increased it —
    e.g. old_quantity=857, current quantity=2909.261, already debited=857:
    the old branch computed `857 - 857 = 0` (wrong — pinned to the obsolete
    baseline) instead of `2909.261 - 857 = 2052.261` (correct — reflects the
    amendment). Removed entirely; this is now the single, unconditional
    formula for every licence item, restricted or not.
    """
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)

    credit = to_decimal(instance.quantity, DEC_0)
    debited = agg_values['debited_qty'] + agg_values['aro_qty']
    allotted = agg_values['allotted_qty']
    direct_sale_qty = agg_values['direct_sale_qty']
    # D-F (owner 2026-11-20): no whole-unit floor; Decimal, 3 dp, floored at 0.
    value = credit - debited - allotted - direct_sale_qty
    return max(value, DEC_0).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def calculate_debited_quantity(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return round(agg_values['debited_qty'] + agg_values['aro_qty'] + agg_values['direct_sale_qty'], 2)


def calculate_allotted_quantity(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    # Not part of the A-2 change: keep the historical float rounding exactly.
    return round(to_float(agg_values['allotted_qty']), 2)


def calculate_debited_value(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return round_decimal(agg_values['debited_value'] + agg_values['aro_value'], 2)


def calculate_allotted_value(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return round_decimal(agg_values['allotted_value'], 2)


def calculate_available_value(instance):
    """
    D-A / D-D (owner 2026-11-20): delegates to the single live formula in
    `apps.license.services.item_live_values` (also used by the signal writer).
    The former serial-1 "licence full balance" carve-out is superseded by D-A
    (override off -> licence balance for every row; override on -> item value,
    both capped at max(licence balance, 0)).
    """
    from apps.license.services.item_live_values import compute_stored_available

    return compute_stored_available([instance])[instance.pk][0]


def update_balance_values(item):

    # OPTIMIZATION: Get all aggregated values in just 2 queries instead of 6
    agg_values = _get_aggregated_values(item)

    values = {
        'debited_quantity': calculate_debited_quantity(item, agg_values),
        'allotted_quantity': calculate_allotted_quantity(item, agg_values),
        'allotted_value': calculate_allotted_value(item, agg_values),
        'debited_value': calculate_debited_value(item, agg_values),
    }
    # D-D: the stored available_value/available_quantity come from ONE function.
    from apps.license.services.item_live_values import compute_stored_available
    values['available_value'], values['available_quantity'] = compute_stored_available([item])[item.pk]

    # Flags if a value has changed
    is_changed = False

    # Iterate over each item in the dictionary
    for attr, value in values.items():
        # If the item's current value is different from the new value, update it
        if to_decimal(getattr(item, attr), DEC_0) != to_decimal(value, DEC_0):
            setattr(item, attr, value)
            is_changed = True

    # If any values have been changed, save the item
    # Use update_fields to only save changed fields and avoid triggering full model validation
    if is_changed:
        item.save(update_fields=[
            'available_quantity', 'debited_quantity', 'allotted_quantity',
            'allotted_value', 'debited_value', 'available_value'
        ])

    # Check and update license is_null if balance_cif < 100 (same rule as update_license_flags)
    if item.license:
        LicenseFlags = apps.get_model("license", "LicenseFlags")

        license = item.license
        balance_cif = license.get_balance_cif
        is_null = balance_cif < NULL_BALANCE_THRESHOLD
        if license.is_null != is_null:
            LicenseFlags.objects.update_or_create(
                license=license,
                defaults={'is_null': is_null},
            )
