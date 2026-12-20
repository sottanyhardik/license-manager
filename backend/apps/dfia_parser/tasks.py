"""Celery entry points. Payloads are database ids only."""
from celery import shared_task

from .services import discovery, pipeline

QUEUE = "celery"


@shared_task(name="dfia_parser.discover")
def discover_task():
    stats = discovery.scan()
    from .models import ParserDocument, Status
    ids = list(ParserDocument.objects.filter(status=Status.DISCOVERED).values_list("id", flat=True))
    for i in ids:
        process_document_task.delay(i)
    return {**stats, "queued": len(ids)}


@shared_task(name="dfia_parser.process", bind=True, acks_late=True, max_retries=2, soft_time_limit=900, time_limit=960)
def process_document_task(self, doc_id: int):
    """Runs extract/OCR/classify/parse/validate for one file; retries only on infrastructure errors."""
    try:
        return pipeline.process(doc_id)
    except Exception as exc:  # DB/Redis hiccups; PDF problems are handled inside pipeline.process
        raise self.retry(exc=exc, countdown=30)


def enqueue(doc_ids):
    from .models import ParserDocument, Status
    ParserDocument.objects.filter(pk__in=doc_ids).exclude(status=Status.DUPLICATE).update(status=Status.QUEUED)
    for i in doc_ids:
        process_document_task.delay(i)
