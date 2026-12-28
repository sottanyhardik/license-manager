"""ORM writes for the universal-allocation views (extracted verbatim; no logic change)."""
from __future__ import annotations

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.license.models import LicenceAllocationConfiguration


def delete_instance(instance):
    instance.delete()


def delete_draft_configuration(pk):
    with transaction.atomic():
        locked = LicenceAllocationConfiguration.objects.select_for_update().get(pk=pk)
        if locked.status != LicenceAllocationConfiguration.STATUS_DRAFT:
            raise ValidationError("Only draft configurations can be deleted.")
        locked.delete()


def save_instance(instance, **kwargs):
    instance.save(**kwargs)
