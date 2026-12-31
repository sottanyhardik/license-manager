"""
Merge one ItemNameModel into an owner-chosen canonical item. Dry run unless --apply.

Usage:
  python manage.py merge_item_name_into --source 280 --target 90 [--apply]

Repoints every row that references the source item to the target, then deactivates
the source (never deletes it). Aborts without writing when the two items have
different norms, or when a licence would end up with two plans on the target.
Re-run the Item Pivot / replan for the affected licences afterwards.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction

from apps.core.models import ItemNameModel
from apps.license.models import LicenseItemPlan


class Command(BaseCommand):
    help = "Merge a source ItemNameModel into a chosen target (dry run by default; no delete)."

    def add_arguments(self, parser):
        parser.add_argument("--source", type=int, required=True)
        parser.add_argument("--target", type=int, required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, source, target, apply, **options):
        if source == target:
            raise CommandError("source and target must differ")
        src, dst = ItemNameModel.objects.get(pk=source), ItemNameModel.objects.get(pk=target)
        src_norms = set(src.norms.values_list("pk", flat=True))
        if not src_norms <= set(dst.norms.values_list("pk", flat=True)):
            raise CommandError(f"{src.name!r} has norms the target lacks; add them to the target first")

        # Every FK/M2M that points at ItemNameModel, found from the model graph so none is missed.
        refs = []
        for rel in ItemNameModel._meta.related_objects:
            if rel.related_model is ItemNameModel.norms.through:
                continue
            qs = rel.related_model.objects.filter(**{rel.field.name: src})
            if qs.exists():
                refs.append((rel, qs))
        self.stdout.write(f"{src.pk} {src.name!r} -> {dst.pk} {dst.name!r}")
        for rel, qs in refs:
            self.stdout.write(f"  {rel.related_model.__name__}.{rel.field.name}: {qs.count()}")

        # One plan per licence on the target: stop if the merge would create a second one.
        for rel, qs in refs:
            if rel.related_model is LicenseItemPlan:
                licences = set(qs.values_list("license_id", flat=True))
                clash = LicenseItemPlan.objects.filter(item_name=dst, license_id__in=licences, is_active=True).count()
                if clash:
                    raise CommandError(f"{clash} licences already plan the target; resolve manually")

        if not apply:
            self.stdout.write("DRY RUN - nothing written. Re-run with --apply.")
            return
        with transaction.atomic():
            for rel, qs in refs:
                if isinstance(rel.field, models.ManyToManyField):
                    raise CommandError(f"M2M {rel.related_model.__name__}.{rel.field.name} needs manual handling")
                qs.update(**{rel.field.name: dst})
            src.is_active = False
            src.save(update_fields=["is_active"])
        self.stdout.write(self.style.SUCCESS("Merged; source deactivated, not deleted."))
