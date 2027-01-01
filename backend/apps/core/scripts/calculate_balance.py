from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Sum

from apps.core.constants import ARO, DEBIT, DEC_0
from apps.core.utils.decimal_utils import to_decimal, to_float
from apps.core.business_rules.policy import NULL_BALANCE_THRESHOLD, quantize_money

# Stored precision: quantities 3dp (approved), values 2dp (business_rules.policy money rule).
QTY_PLACES = Decimal("0.001")


def _q3(value) -> Decimal:
    return to_decimal(value, DEC_0).quantize(QTY_PLACES, rounding=ROUND_HALF_UP)


def _get_aggregated_values(instance):
    """
    Compute item-level debit/allotment aggregations.

    item_details (RowDetails):
      When the caller has prefetched 'item_details' the debited sums are computed
      in Python from the cache — zero extra queries. Filter is purely on
      transaction_type, a direct column with no FK traversal, so the Python
      result is bit-for-bit identical to the SQL SUM(... WHERE transaction_type='D').

    allotment_details (AllotmentItems):
      `allotted_qty`/`allotted_value` (AT-type, outstanding-only) are computed
      via `LicenseBalanceCalculator.get_outstanding_allotment_totals` — the
      SAME Balance Engine query (`Exists()` against the real `BillOfEntryModel
      .allotment` M2M, plus `BOEAllotmentAllocation` partial-allocation
      netting) the Financial/Customs Ledgers and Item Summary use, so this
      stored-field writer can never structurally drift from them. `aro_qty`/
      `aro_value` (ARO-type, folded into "debited" rather than "allotted")
      use the same netted rows, filtered on the real code constants.ARO ('AR').
    """
    from apps.license.services.balance_calculator import ItemBalanceCalculator, LicenseBalanceCalculator

    from apps.bill_of_entry.models import genuinely_hidden_boe_ids
    from apps.license.services.balance_calculator import exclude_hidden

    prefetch_cache = getattr(instance, '_prefetched_objects_cache', {})

    # ------------------------------------------------------------------ #
    # item_details (RowDetails): DEBIT rows, EXCLUDING genuinely hidden   #
    # (previous-owner) BOEs, exactly like the Decimal service does.       #
    # ------------------------------------------------------------------ #
    if 'item_details' in prefetch_cache:
        rows = [r for r in prefetch_cache['item_details'] if r.transaction_type == DEBIT]
        hidden = genuinely_hidden_boe_ids(boe_ids={r.bill_of_entry_id for r in rows if r.bill_of_entry_id}) if rows else set()
        rows = [r for r in rows if r.bill_of_entry_id not in hidden]
        debited_qty = sum((to_decimal(r.qty, DEC_0) for r in rows), DEC_0)
        debited_value = sum((to_decimal(r.cif_fc, DEC_0) for r in rows), DEC_0)
    else:
        item_agg = exclude_hidden(instance.item_details.filter(transaction_type=DEBIT)).aggregate(
            debited_qty=Sum('qty'), debited_value=Sum('cif_fc'),
        )
        debited_qty = to_decimal(item_agg['debited_qty'], DEC_0)
        debited_value = to_decimal(item_agg['debited_value'], DEC_0)

    # ------------------------------------------------------------------ #
    # allotment_details (AllotmentItems): ARO stays a plain local aggregate;
    # AT (outstanding, BOE-link-excluded) delegates to the shared Balance
    # Engine helper — one extra query, but this function already runs
    # per-item (from a per-item save signal), so it's not a new N+1 pattern.
    # ------------------------------------------------------------------ #
    # Same Balance Engine rows as AT (BOE-link exclusion + partial-allocation
    # netting): an AR already realised by a BOE debit must not count twice.
    aro_agg = LicenseBalanceCalculator.get_allotment_rows(instance.license).filter(
        item=instance, allotment__type=ARO,
    ).aggregate(aro_qty=Sum('contributed_qty'), aro_value=Sum('contributed'))
    allotted_qty, allotted_value = LicenseBalanceCalculator.get_outstanding_allotment_totals(instance)
    direct_sale_qty = ItemBalanceCalculator.calculate_direct_sale_quantity(instance)

    return {
        'debited_qty': debited_qty,
        'debited_value': debited_value,
        'aro_qty': to_decimal(aro_agg['aro_qty'], DEC_0),
        'aro_value': to_decimal(aro_agg['aro_value'], DEC_0),
        'allotted_qty': to_decimal(allotted_qty, DEC_0),
        'allotted_value': to_decimal(allotted_value, DEC_0),
        'direct_sale_qty': to_decimal(direct_sale_qty, DEC_0),
    }


def calculate_available_quantity(instance, agg_values=None):
    """
    Available Quantity = current stored licence item quantity − Debited −
    Outstanding (unlinked) Allotted, and direct SALE quantity (a SALE with
    no BOE), floored at 0. A BOE-linked sale is excluded because its BOE is
    already the physical debit.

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

    from apps.license.services.balance_calculator import ItemBalanceCalculator

    # Same formula object as the Decimal service (ItemBalanceCalculator.available_from_components).
    return _q3(ItemBalanceCalculator.available_from_components(
        instance.quantity,
        agg_values['debited_qty'] + agg_values['aro_qty'],
        agg_values['allotted_qty'],
        agg_values['direct_sale_qty'],
    ))


def calculate_debited_quantity(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return _q3(agg_values['debited_qty'] + agg_values['aro_qty'] + agg_values['direct_sale_qty'])


def calculate_allotted_quantity(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return _q3(agg_values['allotted_qty'])


def calculate_debited_value(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return quantize_money(agg_values['debited_value'] + agg_values['aro_value'])


def calculate_allotted_value(instance, agg_values=None):
    if agg_values is None:
        agg_values = _get_aggregated_values(instance)
    return quantize_money(agg_values['allotted_value'])


def calculate_available_value(instance):
    """
    Single source of truth: `LicenseImportItemsModel.available_value_calculated`
    (condition_type `%`-pool + 0.01-CIF-marker aware) — the same property
    `apps.license.signals._update_all_import_items_available_value` writes
    from the item-save signal. Previously this re-derived its own formula
    (a bare `LicenseBalanceCalculator.calculate_balance()` call, blind to
    both the pool and marker rules), which could disagree with that other
    writer for restricted/marker items. The one carve-out that ISN'T part
    of the pooled property: if every OTHER item on the licence has zero
    CIF, serial_number 1 takes the licence's full balance directly.

    BL-LEDGER-02: that "full balance" now reads the LIVE
    `LicenseBalanceCalculator.calculate_financial_balance()` figure rather
    than `instance.license.balance_cif` (the denormalized `LicenseBalance`
    cache) — the cache has no signal on reconciliation-allocation changes
    and can go stale, while this rule's business semantics ("serial 1
    absorbs the licence's full balance when nothing else carries CIF")
    are unchanged; only the source of "full balance" is now guaranteed
    live instead of potentially stale.
    """
    from apps.license.models import LicenseImportItemsModel
    from apps.license.services.balance_calculator import LicenseBalanceCalculator

    if instance.license:
        all_import_items = LicenseImportItemsModel.objects.filter(license=instance.license)
        other_items = [item for item in all_import_items if item.serial_number != 1]
        all_others_zero_cif = all(
            to_float(item.cif_fc) == 0 and to_float(item.cif_inr) == 0
            for item in other_items
        ) if other_items else False

        if all_others_zero_cif and instance.serial_number == 1:
            live_balance = LicenseBalanceCalculator.calculate_financial_balance(instance.license)
            return round(to_float(live_balance), 2)

    return round(to_float(instance.available_value_calculated), 2)


def update_balance_values(item):
    from decimal import Decimal

    # OPTIMIZATION: Get all aggregated values in just 2 queries instead of 6
    agg_values = _get_aggregated_values(item)

    values = {
        'available_quantity': calculate_available_quantity(item, agg_values),
        'debited_quantity': calculate_debited_quantity(item, agg_values),
        'allotted_quantity': calculate_allotted_quantity(item, agg_values),
        'allotted_value': calculate_allotted_value(item, agg_values),
        'debited_value': calculate_debited_value(item, agg_values),
        'available_value': calculate_available_value(item),
    }

    # Flags if a value has changed
    is_changed = False

    # Iterate over each item in the dictionary
    for attr, value in values.items():
        # If the item's current value is different from the new value, update it
        if Decimal(str(getattr(item, attr) or 0)) != Decimal(str(value)):
            setattr(item, attr, value)
            is_changed = True

    # CRITICAL: Ensure available_value never exceeds balance_cif_fc
    balance_cif_fc = Decimal(str(item.balance_cif_fc or 0))
    current_available = Decimal(str(item.available_value or 0))
    if current_available > balance_cif_fc:
        item.available_value = balance_cif_fc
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
        from apps.license.models import LicenseFlags

        license = item.license
        balance_cif = license.get_balance_cif
        is_null = balance_cif < NULL_BALANCE_THRESHOLD
        if license.is_null != is_null:
            LicenseFlags.objects.update_or_create(
                license=license,
                defaults={'is_null': is_null},
            )
