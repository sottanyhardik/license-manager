"""Celery entry points. Nothing here is scheduled by beat: a run starts only when a job is enqueued and dispatched."""
from celery import shared_task

from apps.automation import pipeline
from apps.automation.services import jobs


@shared_task(name="automation.run_job", ignore_result=True)
def run_job(job_id: int) -> None:
    pipeline.run(job_id)


@shared_task(name="automation.dispatch_due", ignore_result=True)
def dispatch_due(limit: int = 20) -> int:
    """Queue one ``run_job`` per due PENDING job (retries whose backoff has elapsed, resumed jobs). Explicit, not scheduled."""
    due = [j.pk for j in jobs.due_jobs(limit=limit)]
    for pk in due:
        run_job.delay(pk)
    return len(due)
