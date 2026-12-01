"""Live item-level available CIF / quantity (owner decisions D-A, D-D, D-F, 2026-11-20).

Single home of the item "available" formulas and of the ONE writer of the stored
``available_value`` / ``available_quantity`` cache columns.

* D-A  value: item-attributed value only when the licence's
  ``individual_item_cif_override`` is literally True, otherwise the licence
  balance; in both cases ``min(value, max(licence balance, 0))``, floored at 0.
  The %-condition pool and the 0.01 marker keep their existing semantics (see
  ``condition_pool._resolve_available_value``).
* D-F  qty: ``qty - debited - outstanding allotted - direct sale``, floor 0,
  Decimal quantized to 0.001 (no whole-unit floor).
* D-D  one writer: ``compute_stored_available`` / ``write_stored_available``
  are used by both the item/licence signal and ``update_balance_values``.

Everything is bulk (fixed number of queries regardless of batch size).
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

DEC_0 = Decimal("0")
_QTY_QUANT = Decimal("0.001")
_VALUE_QUANT = Decimal("0.01")


def item_available_value_map(items, *, financial_balances=None, credit_by_license=None) -> dict[int, Decimal]:
    """D-A live available CIF per item id (bulk). Items must be persisted."""
    from apps.license.services.condition_pool import available_value_bulk_map

    items = [item for item in items if getattr(item, "pk", None) is not None]
    if not items:
        return {}
    options = {"credit_by_license": credit_by_license} if credit_by_license is not None else {}
    return {
        item_id: value if value >= DEC_0 else DEC_0
        for item_id, value in available_value_bulk_map(items, financial_balances=financial_balances, **options).items()
    }


def item_available_qty_map(items, *, debited_quantities=None) -> dict[int, Decimal]:
    """D-F live available quantity per item id (bulk), 3 dp, floored at 0."""
    from apps.license.services.balance_calculator import ItemBalanceCalculator

    items = [item for item in items if getattr(item, "pk", None) is not None]
    if not items:
        return {}
    options = {"debited_quantities": debited_quantities} if debited_quantities is not None else {}
    return {
        item_id: qty.quantize(_QTY_QUANT, rounding=ROUND_HALF_UP)
        for item_id, qty in ItemBalanceCalculator.calculate_available_quantity_for_items(items, **options).items()
    }


def compute_stored_available(items) -> dict[int, tuple[Decimal, Decimal]]:
    """``{item_id: (available_value 2dp, available_quantity 3dp)}`` — the values
    the stored cache columns must hold (their DB precision)."""
    items = list(items)
    value_map = item_available_value_map(items)
    qty_map = item_available_qty_map(items)
    return {
        item.pk: (
            value_map.get(item.pk, DEC_0).quantize(_VALUE_QUANT, rounding=ROUND_HALF_UP),
            qty_map.get(item.pk, DEC_0),
        )
        for item in items
        if getattr(item, "pk", None) is not None
    }


def write_stored_available(items) -> int:
    """Refresh the stored ``available_value`` / ``available_quantity`` cache for
    ``items`` with a bulk ``.update()`` (no signals, no recursion). Returns the
    number of rows changed. Also updates the passed instances."""
    from apps.license.models import LicenseImportItemsModel

    items = list(items)
    computed = compute_stored_available(items)
    changed = 0
    for item in items:
        pair = computed.get(item.pk)
        if pair is None:
            continue
        value, qty = pair
        if item.available_value != value or item.available_quantity != qty:
            LicenseImportItemsModel.objects.filter(pk=item.pk).update(
                available_value=value, available_quantity=qty,
            )
            item.available_value, item.available_quantity = value, qty
            changed += 1
    return changed
