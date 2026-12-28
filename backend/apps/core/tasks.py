"""
Core periodic tasks — exchange rate sync from DGFT, etc.
"""
import logging

from celery import shared_task
from django.core.management import call_command


logger = logging.getLogger(__name__)


@shared_task(name="core.tasks.fetch_exchange_rates", soft_time_limit=120, time_limit=180)
def fetch_exchange_rates():
    """
    Scheduled task to fetch the latest customs exchange rates from DGFT
    and write them to ExchangeRateModel.

    Scheduled daily at 07:30 IST (02:00 UTC).

    A failure is re-raised so Celery records FAILURE (visible to monitoring).  No
    auto-retry: the usual failure is a DGFT WAF 403, which a retry cannot fix.
    """
    try:
        call_command("fetch_exchange_rates", "--quiet")
        logger.info("Exchange rate sync complete")
        return {"success": True}
    except Exception:
        logger.exception("Exchange rate sync failed")
        raise
