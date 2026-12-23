"""Refresh current owner + DGFT transfer status for every licence that has a Bill of Entry row."""
from celery import shared_task
from django.core.cache import cache
from redis.exceptions import LockError

DGFT_REFRESH_LIMIT = 24 * 60 * 60


@shared_task(bind=True, ignore_result=False, time_limit=DGFT_REFRESH_LIMIT)
def refresh_boe_licence_ownership(self, licence_ids):
    from apps.license.management.commands.update_license_ownership import get_dgft_ownership_credentials

    if not all(get_dgft_ownership_credentials()[:3]):
        return {"error": "DGFT credentials are not configured."}
    try:
        with cache.lock("boe:dgft-ownership-refresh", timeout=DGFT_REFRESH_LIMIT + 60, blocking_timeout=0):
            return _refresh(self, licence_ids)
    except LockError:
        return {"error": "A DGFT refresh is already running."}


def _refresh(task, licence_ids):
    from apps.license.management.commands.update_license_ownership import DGFT_PROXY, fetch_and_update_ownership
    from apps.license.models import LicenseDetailsModel

    licences = LicenseDetailsModel.objects.filter(pk__in=licence_ids).select_related("exporter", "ownership").order_by("pk")
    progress = {"total": len(licence_ids), "updated": 0, "failed": len(licence_ids) - licences.count()}
    task.update_state(state="PROGRESS", meta=progress)
    for licence in licences.iterator(chunk_size=250):
        task.update_state(state="PROGRESS", meta={**progress, "current_licence": licence.license_number})
        try:
            ok = fetch_and_update_ownership(licence, max_retries=1, proxy=DGFT_PROXY)[0]
        except Exception:  # noqa: BLE001 - one bad licence must not stop the run
            ok = False
        progress["updated" if ok else "failed"] += 1
    task.update_state(state="PROGRESS", meta=progress)
    return progress


_SALT = "dgft-ownership-refresh"


def start_refresh(request, licence_ids):
    """Queue the refresh and return the 202 response (shared by the BOE and Licence list buttons)."""
    from django.core import signing
    from kombu.exceptions import OperationalError
    from rest_framework.response import Response

    from apps.license.management.commands.update_license_ownership import get_dgft_ownership_credentials

    if not licence_ids:
        return Response({"detail": "No licences to fetch."})
    if not all(get_dgft_ownership_credentials()[:3]):
        return Response({"detail": "DGFT credentials are not configured."}, status=503)
    try:
        job = refresh_boe_licence_ownership.delay(list(licence_ids))
    except OperationalError:
        return Response({"detail": "The DGFT refresh worker is unavailable."}, status=503)
    return Response({"token": signing.dumps((request.user.pk, job.id), salt=_SALT), "total": len(licence_ids)}, status=202)


def refresh_progress(request):
    from django.core import signing
    from rest_framework.response import Response

    try:
        user_id, job_id = signing.loads(request.query_params.get("token", ""), salt=_SALT, max_age=DGFT_REFRESH_LIMIT + 3600)
    except signing.BadSignature:
        return Response({"detail": "Invalid or expired DGFT refresh token."}, status=404)
    if user_id != request.user.pk:
        return Response(status=404)
    job = refresh_boe_licence_ownership.AsyncResult(job_id)
    if job.state in {"FAILURE", "REVOKED"}:
        return Response({"state": "failed", "error": "The DGFT refresh stopped before completing."})
    if job.state == "SUCCESS":
        return Response({"state": "failed", **job.result} if "error" in job.result else {"state": "completed", **job.result})
    if job.state == "PROGRESS":
        return Response({"state": "running", **job.info})
    return Response({"state": "queued"})
