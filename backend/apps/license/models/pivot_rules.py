"""Editable Item Pivot classification rules.

One row says: "for lines under ``norm_scope``, when ``condition`` holds, the pivot
category is ``category``". ``services.pivot_rule_engine`` walks the rows; the code
defaults in ``services.pivot_rule_defaults`` seed the table and act as the fallback
while it is empty.
"""
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.core.models import AuditModel


class PivotCategoryRule(AuditModel):
    CONFIRMED = "CONFIRMED"
    AMBIGUOUS = "AMBIGUOUS"
    FIRST = "FIRST"
    UNIQUE = "UNIQUE"

    norm_scope = models.CharField(
        max_length=20, blank=True, default="", db_index=True,
        help_text="SION norm that owns this rule (e.g. A3627, C969). Blank = generic rule used by every norm.",
    )
    stage = models.PositiveSmallIntegerField(
        default=0, help_text="Rules are evaluated stage by stage, then by priority inside a stage.",
    )
    priority = models.IntegerField(default=100, help_text="Lower is checked first.")
    category = models.CharField(max_length=120, help_text="Pivot column the line is placed in.")
    outcome = models.CharField(
        max_length=10, default=CONFIRMED,
        choices=[(CONFIRMED, "Classify"), (AMBIGUOUS, "Ambiguous: leave unclassified for review")],
    )
    resolution = models.CharField(
        max_length=10, default=FIRST,
        choices=[(FIRST, "First match wins"), (UNIQUE, "Only if exactly one category matches in the stage")],
    )
    condition = models.JSONField(
        default=dict,
        help_text='Tree: {"operator": "AND|OR|NOT", "conditions": [...]} or a leaf {"op": ..., "value": [...]}.',
    )
    key = models.CharField(max_length=160, blank=True, default="", help_text="Stable diagnostic id of the rule.")
    reason = models.CharField(max_length=255, blank=True, default="")
    multi_signals = models.JSONField(
        default=list, blank=True,
        help_text="Conditions that, when more than one holds, flag the line as a multi-product line.",
    )
    sort_order = models.IntegerField(default=99, help_text="Fallback column order (lower first).")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("norm_scope", "stage", "priority", "id")
        indexes = [models.Index(fields=("norm_scope", "is_active", "stage", "priority"))]

    def __str__(self):
        return f"{self.norm_scope or 'GENERIC'}: {self.category} ({self.key or self.pk})"


@receiver([post_save, post_delete], sender=PivotCategoryRule)
def _drop_rule_cache(sender, **kwargs):
    from apps.license.services.pivot_rule_engine import clear_cache

    clear_cache()


class PivotNormColumns(AuditModel):
    """Display order of the Item Pivot columns of one SION norm.

    One row per norm. ``categories`` come first, in this order; the norm's other categories follow
    by their rules' ``sort_order``. ``position`` orders the norm blocks (lower first); norms without
    a row come after every block. Display only: classification never reads this table.
    """
    norm_scope = models.CharField(max_length=20, unique=True)
    position = models.IntegerField(default=100, help_text="Order of this norm's block of columns (lower first).")
    categories = models.JSONField(default=list, help_text="Leading column names, in display order.")

    class Meta:
        ordering = ("position", "norm_scope")

    def __str__(self):
        return f"{self.norm_scope} columns ({len(self.categories)})"


@receiver([post_save, post_delete], sender=PivotNormColumns)
def _drop_column_cache(sender, **kwargs):
    from apps.license.services.pivot_rule_engine import clear_cache

    clear_cache()
