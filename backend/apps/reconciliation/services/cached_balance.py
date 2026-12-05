from django.db import transaction
from django.shortcuts import get_object_or_404

from apps.license.models import LicenseImportItemsModel
from apps.reconciliation.models import ReconciliationLog
from apps.reconciliation.selectors import cached_balance_reconciliation_snapshot


@transaction.atomic
def reconcile_cached_balance(import_item_id, *, dry_run, reason, user):
    items = LicenseImportItemsModel.objects.select_related("license").prefetch_related("items")
    if not dry_run:
        items = items.select_for_update(of=("self",))
    item = get_object_or_404(items, pk=import_item_id)
    snapshot = cached_balance_reconciliation_snapshot(item)
    before = {
        "available_quantity": str(snapshot["stored_available_quantity"]),
        "available_value": str(snapshot["stored_available_cif"]),
    }
    after = {
        "available_quantity": str(snapshot["canonical_available_quantity"]),
        "available_value": str(snapshot["canonical_available_cif"]),
    }
    result = {
        "dry_run": dry_run,
        "import_item_id": item.id,
        "before": before,
        "after": after,
        "discrepancies": snapshot["discrepancies"],
        "source_completeness": snapshot["source_completeness"],
        "warnings": snapshot["warnings"],
    }
    if dry_run or snapshot["source_completeness"] == "INCOMPLETE":
        return result

    item.available_quantity = snapshot["canonical_available_quantity"]
    item.available_value = snapshot["canonical_available_cif"]
    item.save(update_fields=["available_quantity", "available_value"])
    ReconciliationLog.objects.create(
        action=ReconciliationLog.ACTION_RECALCULATE,
        license_item=item,
        before=before,
        after=after,
        reason=reason,
        user=user,
    )
    result["applied"] = True
    return result
