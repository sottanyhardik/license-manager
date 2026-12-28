"""Single place that persists the stored licence balance (keeps financial writes out of task/view modules)."""
from __future__ import annotations

from decimal import Decimal

from apps.license.models import LicenseBalance


def store_license_balance(lic, balance: Decimal) -> bool:
    """Overwrite ``balance_cif`` with the freshly calculated value; return True if it changed."""
    row, _ = LicenseBalance.objects.get_or_create(license=lic)
    changed = (row.balance_cif or Decimal("0")) != balance
    LicenseBalance.objects.filter(pk=row.pk).update(balance_cif=balance)
    if hasattr(lic, "balance"):
        lic.balance.refresh_from_db(fields=["balance_cif"])
    return changed
