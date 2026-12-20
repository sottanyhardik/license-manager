"""Page-level batch of ``authoritative_available_cif`` for BOE list rows.

Per row the serializer used to call ``effective_source_row_cif_available``
(~8 queries).  Its result is ``max(effective, 0)`` where ``effective`` is:

* LEGACY / NULL / False override -> the licence Financial Balance
  (``licence.get_balance_cif`` == ``calculate_financial_balance``), per licence;
* INDIVIDUAL_ITEM (literal True)  -> ``ItemBalanceCalculator.calculate_item_balance``.

This module selects the branch via ``resolve_effective_cif_mode`` and reuses the
existing bulk helpers; items without a positive own CIF keep the exact per-item
call (memoised), so values are identical.  Query count is fixed for licences
with attributed CIF and bounded by the distinct zero-CIF INDIVIDUAL items otherwise.
"""
from __future__ import annotations

from decimal import Decimal

from apps.license.services.balance_calculator import (
    ItemBalanceCalculator,
    LicenseBalanceCalculator,
)
from apps.license.services.effective_cif_mode import INDIVIDUAL_ITEM, resolve_effective_cif_mode

_ZERO = Decimal("0")


def build_row_availability_map(detail_rows) -> dict:
    """`{import_item_id: Decimal}` executable available CIF for the rows' items."""
    items = {}
    for row in detail_rows:
        item = row.sr_number
        if item is not None and item.pk is not None:
            items.setdefault(item.pk, item)

    legacy_licence_ids = set()
    individual_items = []
    for item in items.values():
        licence = item.license
        if resolve_effective_cif_mode(licence) == INDIVIDUAL_ITEM:
            individual_items.append(item)
        else:
            legacy_licence_ids.add(licence.pk)

    licence_balances = (
        LicenseBalanceCalculator.calculate_financial_balance_for_licenses(sorted(legacy_licence_ids))
        if legacy_licence_ids else {}
    )
    attributed = (
        ItemBalanceCalculator.calculate_item_attributed_balances_for_items(individual_items)
        if individual_items else {}
    )

    result = {}
    for item_id, item in items.items():
        if resolve_effective_cif_mode(item.license) == INDIVIDUAL_ITEM:
            if item_id in attributed:
                value = attributed[item_id]
            else:
                value = ItemBalanceCalculator.calculate_item_balance(item)
        else:
            value = licence_balances[item.license.pk]
        result[item_id] = max(Decimal(str(value or 0)), _ZERO)
    return result
