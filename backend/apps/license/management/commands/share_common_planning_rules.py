"""Make named planning rules common across norms by copying the E126 rule (and its rows) onto the other norms.

Owner decision 2026-12-23: PP, ALUMINIUM FOIL and PACKING MATERIAL are common to E126, E5, E1, E132 and A3627,
with the E126 values. Rules stay one row per SION (no shared-rule schema); this copies them per SION.

- dry-run by default (everything rolled back); ``--apply`` writes, in one transaction;
- the source rule must exist on E126; every import item used must belong to the target norm or the command aborts;
- existing target rules of the same name are overwritten (expression, price, unit, strategy, item, rows) and
  activated; their stable_key and (when already active) priority are kept; new rules get the next free priority.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.models import SionNormClassModel
from apps.license.models import SionPlanningRule
from apps.license.services.sion_rule_engine import SionRulePriorityService

SOURCE = "E126"
TARGETS = ("E1", "E5", "E132", "A3627")
NAMES = ("PP", "ALUMINIUM FOIL", "PACKING MATERIAL")
FIELDS = ("expression", "max_unit_price", "unit", "strategy", "import_item", "rule_type",
          "percentage_constraint", "cif_restriction_percentage")
ROW_FIELDS = ("import_item_id", "min_unit_price", "max_unit_price", "preferred_unit_price",
              "cif_restriction_percentage", "priority")


class _DryRun(Exception):
    pass


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="write the changes (default: dry-run)")

    def handle(self, *args, apply=False, **opts):
        try:
            with transaction.atomic():
                self._run()
                if not apply:
                    raise _DryRun
        except _DryRun:
            self.stdout.write(self.style.WARNING("DRY RUN - nothing written. Re-run with --apply."))
            return
        self.stdout.write(self.style.SUCCESS("Applied."))

    def _run(self):
        sions = {s.norm_class: s for s in SionNormClassModel.objects.filter(norm_class__in=(SOURCE, *TARGETS))}
        missing = {SOURCE, *TARGETS} - set(sions)
        if missing:
            raise CommandError(f"Unknown norms: {sorted(missing)}")
        for name in NAMES:
            src = SionPlanningRule.objects.filter(sion=sions[SOURCE], name=name).first()
            if src is None:
                raise CommandError(f"{SOURCE} has no rule named {name!r}.")
            rows = list(src.unit_value_rows.values(*ROW_FIELDS))
            item_ids = {r["import_item_id"] for r in rows} | ({src.import_item_id} if src.import_item_id else set())
            for code in TARGETS:
                sion = sions[code]
                bad = [i for i in item_ids if not self._belongs(i, sion)]
                if bad:
                    raise CommandError(f"{name}: import items {bad} do not belong to {code}.")
                rule = SionPlanningRule.objects.filter(sion=sion, name=name).first()
                values = {f: getattr(src, f) for f in FIELDS}
                if rule is None:
                    rule = SionPlanningRule.objects.create(
                        sion=sion, name=name, is_active=True,
                        priority=SionRulePriorityService.next_priority(sion.pk), **values)
                    action = "created"
                else:
                    priority = rule.priority if rule.is_active else SionRulePriorityService.next_priority(sion.pk)
                    for f, v in values.items():
                        setattr(rule, f, v)
                    rule.is_active, rule.priority = True, priority
                    rule.save()
                    action = "updated"
                rule.unit_value_rows.all().delete()
                for r in rows:
                    rule.unit_value_rows.create(**r)
                self.stdout.write(f"{code:6} {name:17} {action} id={rule.pk} price={rule.max_unit_price} rows={len(rows)}")

    @staticmethod
    def _belongs(item_id, sion):
        from apps.core.models import ItemNameModel
        item = ItemNameModel.objects.get(pk=item_id)
        return item.norms.filter(pk=sion.pk).exists() or item.sion_norm_class_id == sion.pk
