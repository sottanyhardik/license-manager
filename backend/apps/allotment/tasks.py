"""Refresh DGFT transfer history for licences linked to allotments."""

from celery import shared_task
from django.core.cache import cache
from redis.exceptions import LockError

from apps.license.models import LicenseDetailsModel, LicenseOwnership, LicenseTransferModel

DGFT_REFRESH_LIMIT = 24 * 60 * 60


@shared_task(bind=True, ignore_result=False, time_limit=DGFT_REFRESH_LIMIT)
def refresh_allotted_dgft_transfers(self, licence_ids, summary):
    from apps.license.management.commands.update_license_ownership import (
        get_dgft_ownership_credentials,
    )

    if not all(get_dgft_ownership_credentials()[:3]):
        return {"error": "DGFT credentials are not configured."}

    try:
        with cache.lock("allotments:dgft-transfer-refresh", timeout=DGFT_REFRESH_LIMIT + 60, blocking_timeout=0):
            return _refresh_linked_transfers(self, licence_ids, summary)
    except LockError:
        return {"error": "A DGFT refresh is already running."}


def _refresh_linked_transfers(task, licence_ids, summary):
    from apps.license.management.commands.update_license_ownership import fetch_and_update_ownership

    licences = LicenseDetailsModel.objects.filter(pk__in=licence_ids).select_related("exporter", "ownership").order_by("pk")
    progress = {**summary, "updated": 0, "unchanged": 0, "failed": summary["total"] - licences.count()}
    task.update_state(state="PROGRESS", meta=progress)
    for licence in licences.iterator(chunk_size=250):
        task.update_state(state="PROGRESS", meta={**progress, "current_licence": licence.license_number})
        history = LicenseTransferModel.objects.filter(license=licence).order_by("pk").values()
        previous = list(history.all())
        ownership = getattr(licence, "ownership", None)
        previous_state = getattr(ownership, "dgft_transfer_lookup", "")
        success, result, _ = fetch_and_update_ownership(licence, max_retries=1, transfers_only=True)
        if success:
            state = "no_transfer" if result["no_transfer"] else "history"
        else:
            state = "unavailable"
        LicenseOwnership.objects.update_or_create(license=licence, defaults={"dgft_transfer_lookup": state})
        if success and state == previous_state and previous == list(history):
            progress["unchanged"] += 1
        progress["updated" if success else "failed"] += 1
        task.update_state(state="PROGRESS", meta=progress)
    return progress
