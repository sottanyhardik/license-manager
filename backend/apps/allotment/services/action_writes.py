"""ORM write helpers extracted from allotment action views (pure extraction)."""
from django.db import transaction

from apps.allotment.models import AllotmentActionRequest


def get_or_create_allocate_request(allotment, idempotency_key, request_fingerprint):
    return AllotmentActionRequest.objects.select_for_update().get_or_create(
        allotment=allotment,
        action=AllotmentActionRequest.ACTION_ALLOCATE_ITEMS,
        idempotency_key=idempotency_key,
        defaults={"request_fingerprint": request_fingerprint},
    )


def store_action_response(record, payload, response_status):
    record.response_payload = payload
    record.response_status = response_status
    record.save(update_fields=["response_payload", "response_status", "modified_on"])


def save_in_savepoint(item):
    with transaction.atomic():
        item.save()


def delete_item(item):
    item.delete()
