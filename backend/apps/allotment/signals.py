# allotment/signals.py
from django.db.models import Exists, OuterRef
from django.db.models.signals import m2m_changed, post_save, post_delete, pre_delete
from django.dispatch import receiver

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel


@receiver(post_save, sender=AllotmentItems)
def update_is_allotted_on_save(sender, instance, created, **kwargs):
    """
    Update is_allotted to True when an AllotmentItems is created or updated
    Balance refresh is deliberately not performed here.  The model-level
    on-commit receiver is the sole balance-refresh path, preventing a
    rolled-back allocation from updating a live licence balance.
    """
    # Prevent recursive signal calls
    if kwargs.get('raw', False):
        return

    if instance.allotment:
        instance.allotment.is_allotted = True
        instance.allotment.save(update_fields=['is_allotted'])

@receiver(post_delete, sender=AllotmentItems)
def update_is_allotted_on_delete(sender, instance, **kwargs):
    """
    Update is_allotted after the requested row is gone.  Never cascade-delete
    sibling allocations from a single-row deallocation.
    """
    try:
        allotment = instance.allotment
        if allotment and not allotment.allotment_details.exists() and allotment.is_allotted:
            allotment.is_allotted = False
            allotment.save(update_fields=['is_allotted'])
    except Exception:
        # A parent cascade may already have removed the allotment.
        pass


# ---------------------------------------------------------------------------
# AllotmentModel.is_boe follows the BOE link (owner decision 2027-01-01: the link is the authority)
# ---------------------------------------------------------------------------
_BoeAllotmentThrough = BillOfEntryModel.allotment.through


def sync_is_boe(allotment_ids) -> None:
    """Set is_boe = "has at least one BOE link" for the given allotments.

    Uses a queryset update on purpose: no save() signals, no modified_on change, so it never rewrites history.
    """
    ids = list(allotment_ids)
    if ids:
        AllotmentModel.objects.filter(pk__in=ids).update(
            is_boe=Exists(_BoeAllotmentThrough.objects.filter(allotmentmodel_id=OuterRef("pk")))
        )


@receiver(m2m_changed, sender=_BoeAllotmentThrough, dispatch_uid="allotment_sync_is_boe_from_boe_link")
def sync_is_boe_from_boe_link(sender, instance, action, reverse, pk_set, **kwargs):
    """Keep the cached flag correct whichever side changes the link (BOE.allotment.set/add/remove/clear or the reverse)."""
    if action == "pre_clear":
        # The ids are gone after the clear, so remember them now.
        instance._is_boe_clear_ids = [instance.pk] if reverse else list(instance.allotment.values_list("pk", flat=True))
        return
    if action == "post_clear":
        sync_is_boe(getattr(instance, "_is_boe_clear_ids", []))
    elif action in ("post_add", "post_remove"):
        sync_is_boe([instance.pk] if reverse else (pk_set or []))


@receiver(pre_delete, sender=BillOfEntryModel, dispatch_uid="allotment_is_boe_remember_links_on_boe_delete")
def remember_links_before_boe_delete(sender, instance, **kwargs):
    """Deleting a BOE drops its link rows without m2m_changed, so note the allotments while the rows still exist."""
    instance._is_boe_delete_ids = list(instance.allotment.values_list("pk", flat=True))


@receiver(post_delete, sender=BillOfEntryModel, dispatch_uid="allotment_is_boe_sync_after_boe_delete")
def sync_is_boe_after_boe_delete(sender, instance, **kwargs):
    sync_is_boe(getattr(instance, "_is_boe_delete_ids", []))
