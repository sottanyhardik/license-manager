"""Append-only allotment ledger rows (AuditEvent). No FK to the item: allotment items can be hard-deleted and the FK is PROTECT."""
from decimal import Decimal

from apps.allotment.models import AuditEvent


def record(action, item, actor, *, qty_before, qty_after, cif_before, cif_after, reason=""):
    return AuditEvent.objects.create(
        action=action, actor=actor if getattr(actor, "pk", None) else None,
        quantity_before=Decimal(qty_before), quantity_after=Decimal(qty_after),
        cif_before=Decimal(cif_before), cif_after=Decimal(cif_after), reason=reason,
        details={"allotment_item_id": item.pk, "allotment_id": item.allotment_id,
                 "import_item_id": item.item_id, "license_id": item.item.license_id if item.item_id else None},
    )
