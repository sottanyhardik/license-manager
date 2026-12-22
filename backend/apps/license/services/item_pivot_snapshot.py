"""Store the Item Pivot produced by a planning run, so planning and the pivot finish together."""
import logging

from django.db import transaction

from apps.license.models import ItemPivotSnapshot

logger = logging.getLogger(__name__)


def refresh_snapshot(sion_norm: str = "", *, source: str, source_ref: str = "") -> ItemPivotSnapshot:
    """Build the pivot with the default report filters and upsert the one row for this norm."""
    from apps.license.api.views.item_pivot_generate import ItemPivotGenerateMixin

    report = ItemPivotGenerateMixin().generate_report(sion_norm=sion_norm or None)
    count = int((report.get("summary") or {}).get("license_count") or 0)
    with transaction.atomic():
        row, _ = ItemPivotSnapshot.objects.update_or_create(
            sion_norm=sion_norm or "",
            defaults={"payload": report, "source": source, "source_ref": source_ref, "license_count": count},
        )
    return row


def schedule_snapshot(sion_norm: str = "", *, source: str, source_ref: str = "") -> None:
    """Queue a refresh after commit; a failure to queue must never fail planning."""
    def _go():
        try:
            from apps.license.tasks import refresh_item_pivot_snapshot
            refresh_item_pivot_snapshot.delay(sion_norm, source, source_ref)
        except Exception:
            logger.exception("Could not queue Item Pivot snapshot refresh for %r", sion_norm)
    transaction.on_commit(_go)
