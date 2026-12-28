"""Financial display fields for the shared Item Report table."""
from apps.core.utils.decimal_utils import to_decimal
from apps.license.services.balance_calculator import ItemBalanceCalculator, LicenseBalanceCalculator
from apps.license.services.item_live_values import item_available_qty_map, item_available_value_map


def item_report_unit_price(quantity, cif, available_quantity, available_balance):
    """The Item Report's original transacted CIF/quantity with live fallback.

    Divided in Decimal (callers pass floats made from Decimal columns; `to_decimal` re-reads their shortest
    decimal form), returned as a float for the JSON response. Float division gave e.g. 0.3 / 0.1 = 2.9999999999999996.
    """
    quantity, cif = to_decimal(quantity), to_decimal(cif)
    available_quantity, available_balance = to_decimal(available_quantity), to_decimal(available_balance)
    if quantity > 0 and cif > 0:
        return float(cif / quantity)
    return float(available_balance / available_quantity) if available_quantity > 0 else 0


def table_financials(items, balances, planned_cif, *, values=None, quantities=None, credits=None, debit_qty=None):
    """Bulk projection of canonical licence totals and raw import-item metrics."""
    ids = [item.pk for item in items]
    if credits is None:
        credits = LicenseBalanceCalculator.calculate_credit_for_licenses({item.license_id for item in items})
    if debit_qty is None:
        debit_qty = ItemBalanceCalculator.calculate_debited_quantity_for_items(ids)
    debit_cif = ItemBalanceCalculator.calculate_debited_cif_for_items(ids)
    if quantities is None:
        quantities = item_available_qty_map(items, debited_quantities=debit_qty)
    if values is None:
        fallback_items = [
            item for item in items if quantities.get(item.pk, 0) > 0
            and ((item.quantity or 0) <= 0 or (item.cif_fc or 0) <= 0)
        ]
        values = item_available_value_map(fallback_items, financial_balances=balances, credit_by_license=credits)
    result = {}
    for item in items:
        quantity = float(item.quantity or 0)
        available_quantity = float(quantities.get(item.pk, 0))
        result[item.pk] = {
            "total_cif": float(credits.get(item.license_id, 0)),
            "balance_cif": float(balances.get(item.license_id, 0)),
            "quantity": quantity,
            "debited_quantity": float(debit_qty.get(item.pk, 0)),
            "debited_cif": float(debit_cif.get(item.pk, 0)),
            "available_quantity": available_quantity,
            "unit_price": item_report_unit_price(
                quantity, float(item.cif_fc or 0), available_quantity, float(values.get(item.pk, 0)),
            ),
            "planned_cif": float(planned_cif.get((item.license_id, item.pk), 0)),
        }
    return result
