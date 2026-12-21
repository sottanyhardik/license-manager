"""Utilization planning models (replan requests, item plans, SION planning).

Split verbatim from core.py; behaviour unchanged.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.constants import DEC_0, DEC_000, UNIT_CHOICES
from apps.core.models import AuditModel


# -----------------------------
# Utilization Planning
# -----------------------------
class LicenseReplanRequest(models.Model):
    """Durable, coalesced request to rebuild one licence's plan asynchronously.

    This is intentionally a request ledger, not a second planning authority.
    The worker delegates to the same SION rule engine as the explicit
    ``auto-plan`` API after the triggering transaction has committed.
    """
    STATUS_PENDING = "pending"
    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_RETRY_PENDING = "retry_pending"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_SUPERSEDED = "superseded"
    # Compatibility alias for the initial implementation.
    STATUS_RETRY = STATUS_RETRY_PENDING
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_QUEUED, "Queued"),
        (STATUS_RUNNING, "Running"),
        (STATUS_RETRY_PENDING, "Retry pending"),
        (STATUS_SUCCEEDED, "Succeeded"),
        (STATUS_FAILED, "Failed"),
        (STATUS_SUPERSEDED, "Superseded"),
    )
    SCOPE_LICENSE = "LICENSE"
    SCOPE_SION = "SION"
    SCOPE_CHOICES = ((SCOPE_LICENSE, "Licence"), (SCOPE_SION, "SION"))

    license = models.ForeignKey(
        "license.LicenseDetailsModel", on_delete=models.CASCADE,
        related_name="replan_requests", db_index=True,
    )
    reason = models.CharField(max_length=100)
    # The worker command scope is explicit.  ``license`` remains the durable
    # per-licence work item used by the sequential SION batch.
    scope = models.CharField(max_length=16, choices=SCOPE_CHOICES, default=SCOPE_LICENSE)
    sion_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    source_model = models.CharField(max_length=128, blank=True, default="")
    source_pk = models.CharField(max_length=128, blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    source_revision = models.PositiveBigIntegerField(default=0)
    planned_revision = models.PositiveBigIntegerField(null=True, blank=True)
    started_source_revision = models.PositiveBigIntegerField(null=True, blank=True)
    requested_at = models.DateTimeField(default=timezone.now, db_index=True)
    queued_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    trigger_count = models.PositiveIntegerField(default=1)
    retry_count = models.PositiveIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True, db_index=True)
    task_id = models.CharField(max_length=255, blank=True, default="")
    celery_task_id = models.CharField(max_length=255, blank=True, default="")
    result = models.JSONField(default=dict, blank=True)
    last_error = models.TextField(blank=True, default="")
    last_error_code = models.CharField(max_length=100, blank=True, default="")
    last_error_message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("-requested_at", "-pk")
        constraints = [
            models.UniqueConstraint(
                fields=["license"],
                condition=models.Q(status__in=["pending", "queued", "running", "retry_pending"]),
                name="one_active_replan_request_per_license",
            ),
        ]

    def __str__(self):
        return f"Replan {self.license_id} ({self.status})"


class LicenseItemPlan(AuditModel):
    """
    User-authored utilization plan line for an import item.

    An import item's total quantity can be SPLIT into several plan lines, each
    optionally tagged with an item name (e.g. milk → WPC / SWP / DWP) and priced
    with a unit price. Each line records planned quantity, unit price and CIF-FC.

    At allotment time (`allocate_items`) the SUM of an item's plan lines acts as
    a CAP: cumulative allotment for the item may not exceed the total planned
    quantity / CIF-FC. Items without any plan line keep the default
    availability-based behavior.

    This is distinct from the norm-derived "planned CIF" produced by the
    E1/E5 waterfall (`services/e1_plan.py` / `e5_plan.py`), which is read-only.
    """
    import_item = models.ForeignKey(
        "license.LicenseImportItemsModel",
        on_delete=models.CASCADE,
        related_name="utilization_plans",
        db_index=True,
    )
    # Optional split label — one of the item's attached item names.
    item_name = models.ForeignKey(
        "core.ItemNameModel",
        on_delete=models.SET_NULL,
        related_name="plan_lines",
        null=True,
        blank=True,
    )
    norm_parent = models.ForeignKey(
        "core.ItemNameNormMembership",
        on_delete=models.PROTECT,
        related_name="planning_lines",
        null=True,
        blank=True,
    )
    child_membership = models.ForeignKey(
        "core.ItemNameChildMembership",
        on_delete=models.PROTECT,
        related_name="planning_lines",
        null=True,
        blank=True,
    )
    # Denormalized for fast per-license querying and shared-pool validation.
    license = models.ForeignKey(
        "license.LicenseDetailsModel",
        on_delete=models.CASCADE,
        related_name="item_plans",
        null=True,
        blank=True,
        db_index=True,
    )
    planned_quantity = models.DecimalField(
        max_digits=15, decimal_places=3, default=DEC_000,
        validators=[MinValueValidator(DEC_000)],
    )
    unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    planned_cif_fc = models.DecimalField(
        max_digits=15, decimal_places=2, default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    planned_cif_inr = models.DecimalField(
        max_digits=15, decimal_places=2, default=DEC_0, null=True, blank=True,
    )
    # Legacy denormalized snapshots retained for migration/reporting
    # compatibility.  They are NOT allocation authority: a plan line's live
    # residual is immutable planned capacity minus `AllotmentItems` ledger
    # debits linked by `plan_line`.  Keeping those values out of validation
    # avoids drift on amend/delete/reopen and prevents a two-decimal plan
    # price from overwriting the canonical allocation CIF.
    remaining_quantity = models.DecimalField(
        max_digits=15, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(DEC_000)],
    )
    remaining_cif_fc = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    note = models.CharField(max_length=500, blank=True, null=True)

    # Snapshot of the group's ALL-TIME live-allotted qty/CIF, taken the
    # moment this line was created (see
    # `plan_enforcement.save_plan_lines_for_license`). `plan_status_for`
    # subtracts this from the CURRENT all-time live-allotted total to get
    # "used since this plan was saved" — deliberately NOT derived from
    # AllotmentItems.created_on, because `allocate_items` "amends" an
    # existing AllotmentItems row in place (qty += ...) when an item is
    # re-allotted into the same allotment, which never advances that row's
    # created_on. A timestamp filter would silently miss any such amendment
    # made after a re-plan; this snapshot doesn't care how the live total
    # changed, only that it did.
    baseline_used_quantity = models.DecimalField(
        max_digits=15, decimal_places=3, default=DEC_000,
    )
    baseline_used_cif_fc = models.DecimalField(
        max_digits=15, decimal_places=2, default=DEC_0,
    )
    planning_rule = models.ForeignKey(
        "license.SionPlanningRule", on_delete=models.PROTECT,
        related_name="generated_plan_lines", null=True, blank=True,
    )
    planning_rule_version = models.PositiveIntegerField(null=True, blank=True)
    planning_rule_priority = models.PositiveIntegerField(null=True, blank=True)
    planning_group = models.ForeignKey(
        "license.PlanningGroup", on_delete=models.PROTECT,
        related_name="generated_plan_lines", null=True, blank=True,
        help_text="Owner-configured planning group that produced this line, when applicable.",
    )
    planning_group_item = models.ForeignKey(
        "license.PlanningGroupItem", on_delete=models.PROTECT,
        related_name="generated_plan_lines", null=True, blank=True,
        help_text="Canonical product membership that produced this line, when applicable.",
    )
    allocation_provenance = models.JSONField(default=dict, blank=True)
    # Lifecycle state is explicit.  An allocation route must never infer an
    # active plan from its target item, a positive quantity, or a stale cache.
    # Existing plans predate lifecycle tracking and are backfilled as active
    # by the additive migration; later cancellation/supersession is recorded
    # without deleting audit history.
    is_active = models.BooleanField(default=True, db_index=True)
    is_deleted = models.BooleanField(default=False, db_index=True)
    is_cancelled = models.BooleanField(default=False, db_index=True)

    def clean(self):
        super().clean()
        if self.is_active and (self.is_deleted or self.is_cancelled):
            raise ValidationError({
                "is_active": "A deleted or cancelled plan line cannot be active.",
            })
        if self.child_membership_id and (
            self.child_membership.norm_parent_id != self.norm_parent_id
            or self.child_membership.product_id != self.item_name_id
        ):
            raise ValidationError({
                "child_membership": "The child membership must match the saved norm parent and product.",
            })

    class Meta:
        indexes = [models.Index(fields=["license"]), models.Index(fields=["import_item"])]
        constraints = [
            models.CheckConstraint(
                condition=~(Q(is_active=True) & (Q(is_deleted=True) | Q(is_cancelled=True))),
                name="license_item_plan_active_not_deleted_or_cancelled",
            ),
            models.CheckConstraint(
                condition=Q(norm_parent__isnull=True, child_membership__isnull=True)
                | Q(norm_parent__isnull=False, child_membership__isnull=False),
                name="license_plan_norm_memberships_paired",
            ),
        ]

    def save(self, *args, **kwargs):
        # Keep the denormalized license in sync with the item's license.
        if self.import_item_id and not self.license_id:
            self.license_id = self.import_item.license_id
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Plan item={self.import_item_id}: qty={self.planned_quantity} cif_fc={self.planned_cif_fc}"


class PlanningGroup(AuditModel):
    """Owner-configurable commercial planning group.

    The group connects canonical ItemNameModel products for planning without
    merging product identities. Actual licence import items, allotments and BOE
    rows continue to carry their original product and source references.
    """

    QUANTITY_SPLIT = "QUANTITY_SPLIT"
    VALUE_OPTIMIZATION = "VALUE_OPTIMIZATION"
    PRIORITY_BASED_QUANTITY = "PRIORITY_BASED_QUANTITY"
    FIXED_RATE_SPLIT = "FIXED_RATE_SPLIT"
    FLEXIBLE_RATE_SPLIT = "FLEXIBLE_RATE_SPLIT"
    PLANNING_MODE_CHOICES = (
        (QUANTITY_SPLIT, "Quantity split"),
        (VALUE_OPTIMIZATION, "Value optimization"),
        (PRIORITY_BASED_QUANTITY, "Priority based quantity"),
        (FIXED_RATE_SPLIT, "Fixed rate split"),
        (FLEXIBLE_RATE_SPLIT, "Flexible rate split"),
    )

    FIXED_RATE = "FIXED"
    FLEXIBLE_RATE = "FLEXIBLE"
    MIXED_RATE = "MIXED"
    RATE_MODE_CHOICES = (
        (FIXED_RATE, "Fixed"),
        (FLEXIBLE_RATE, "Flexible"),
        (MIXED_RATE, "Mixed"),
    )

    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, default="")
    planning_mode = models.CharField(max_length=40, choices=PLANNING_MODE_CHOICES, db_index=True)
    priority = models.PositiveIntegerField(default=100, db_index=True)
    rate_mode = models.CharField(max_length=20, choices=RATE_MODE_CHOICES, default=MIXED_RATE)
    split_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
    )
    min_rate = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    max_rate = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    owner_approved = models.BooleanField(default=False, db_index=True)
    policy = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("priority", "name")
        indexes = [
            models.Index(fields=("is_active", "priority")),
            models.Index(fields=("planning_mode", "is_active")),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(planning_mode__in=[
                    "QUANTITY_SPLIT", "VALUE_OPTIMIZATION", "PRIORITY_BASED_QUANTITY",
                    "FIXED_RATE_SPLIT", "FLEXIBLE_RATE_SPLIT",
                ]),
                name="planning_group_mode_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rate_mode__in=["FIXED", "FLEXIBLE", "MIXED"]),
                name="planning_group_rate_mode_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__gte=1), name="planning_group_priority_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(split_percentage__isnull=True)
                | (models.Q(split_percentage__gte=0) & models.Q(split_percentage__lte=100)),
                name="planning_group_split_pct_0_100",
            ),
            models.CheckConstraint(
                condition=models.Q(min_rate__isnull=True) | models.Q(min_rate__gte=0),
                name="planning_group_min_rate_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(max_rate__isnull=True) | models.Q(max_rate__gte=0),
                name="planning_group_max_rate_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.planning_mode == self.QUANTITY_SPLIT and self.split_percentage is None:
            raise ValidationError({"split_percentage": "Quantity split planning requires a split percentage."})
        if self.planning_mode == self.FIXED_RATE_SPLIT and (
            self.min_rate is None or self.max_rate is None or self.min_rate != self.max_rate
        ):
            raise ValidationError({"min_rate": "Fixed rate split requires a fixed rate."})
        if self.planning_mode == self.FLEXIBLE_RATE_SPLIT and (self.min_rate is None or self.max_rate is None):
            raise ValidationError({"min_rate": "Flexible rate split requires minimum and maximum rates."})
        if self.min_rate is not None and self.max_rate is not None and self.min_rate > self.max_rate:
            raise ValidationError({"min_rate": "Flexible minimum rate cannot exceed maximum rate."})
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValidationError({"effective_to": "Effective-to date must be on or after effective-from date."})

    def __str__(self) -> str:
        return f"{self.name} ({self.planning_mode})"


class PlanningGroupItem(AuditModel):
    """Canonical product membership inside an owner-configured planning group."""

    FIXED_RATE = PlanningGroup.FIXED_RATE
    FLEXIBLE_RATE = PlanningGroup.FLEXIBLE_RATE
    INHERIT_RATE = "INHERIT"
    RATE_MODE_CHOICES = (
        (INHERIT_RATE, "Inherit group"),
        (FIXED_RATE, "Fixed"),
        (FLEXIBLE_RATE, "Flexible"),
    )

    group = models.ForeignKey(PlanningGroup, on_delete=models.PROTECT, related_name="items")
    canonical_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT, related_name="planning_group_memberships",
    )
    priority = models.PositiveIntegerField(default=100, db_index=True)
    split_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
    )
    rate_mode = models.CharField(max_length=20, choices=RATE_MODE_CHOICES, default=INHERIT_RATE)
    rate = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    min_rate = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    max_rate = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    is_active = models.BooleanField(default=True, db_index=True)
    policy = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("group_id", "priority", "canonical_item__name")
        indexes = [
            models.Index(fields=("group", "is_active", "priority")),
            models.Index(fields=("canonical_item", "is_active")),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rate_mode__in=["INHERIT", "FIXED", "FLEXIBLE"]),
                name="planning_group_item_rate_mode_valid",
            ),
            models.UniqueConstraint(
                fields=("group", "canonical_item"),
                condition=models.Q(is_active=True),
                name="uniq_active_planning_group_item",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__gte=1), name="planning_group_item_priority_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(split_percentage__isnull=True)
                | (models.Q(split_percentage__gte=0) & models.Q(split_percentage__lte=100)),
                name="planning_group_item_split_pct_0_100",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__isnull=True) | models.Q(rate__gte=0),
                name="planning_group_item_rate_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(min_rate__isnull=True) | models.Q(min_rate__gte=0),
                name="planning_group_item_min_rate_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(max_rate__isnull=True) | models.Q(max_rate__gte=0),
                name="planning_group_item_max_rate_nonnegative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.rate_mode == self.FIXED_RATE and self.rate is None:
            raise ValidationError({"rate": "Fixed rate membership requires a rate."})
        if self.rate is not None and self.rate <= DEC_0:
            raise ValidationError({"rate": "Membership rate must be positive."})
        if self.rate_mode == self.FLEXIBLE_RATE and (self.min_rate is None or self.max_rate is None):
            raise ValidationError({"min_rate": "Flexible rate membership requires minimum and maximum rates."})
        if self.min_rate is not None and self.max_rate is not None and self.min_rate > self.max_rate:
            raise ValidationError({"min_rate": "Flexible minimum rate cannot exceed maximum rate."})

    def __str__(self) -> str:
        return f"{self.group_id}: {self.canonical_item_id}"


class PlanningGroupVersion(AuditModel):
    """Append-only audit history for owner planning-group configuration."""

    CREATE = "CREATE"
    REVISE = "REVISE"
    ACTIVATE = "ACTIVATE"
    DEACTIVATE = "DEACTIVATE"
    ACTION_CHOICES = (
        (CREATE, "Create"),
        (REVISE, "Revise"),
        (ACTIVATE, "Activate"),
        (DEACTIVATE, "Deactivate"),
    )

    group = models.ForeignKey(PlanningGroup, on_delete=models.PROTECT, related_name="versions")
    version = models.PositiveIntegerField()
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    previous_snapshot = models.JSONField(default=dict, blank=True)
    new_snapshot = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("group_id", "-version", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("group", "version"), name="uniq_planning_group_version"),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="planning_group_version_gte_1",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.group_id} v{self.version} {self.action}"

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Planning group versions are append-only and cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Planning group versions are append-only and cannot be deleted.")


class PlanningGroupConfirmation(AuditModel):
    """Idempotency and audit envelope for PlanningGroup plan confirmation."""

    STATUS_COMPLETED = "COMPLETED"
    STATUS_FAILED = "FAILED"
    STATUS_CHOICES = (
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    )

    group = models.ForeignKey(
        "license.PlanningGroup", on_delete=models.PROTECT, related_name="confirmations"
    )
    idempotency_key = models.CharField(max_length=128)
    request_fingerprint = models.CharField(max_length=64)
    preview_fingerprint = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_COMPLETED)
    response_payload = models.JSONField(default=dict)
    plan_line_ids = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ("-created_on", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("group", "idempotency_key"), name="uniq_planning_group_confirm_key"),
        ]
        indexes = [
            models.Index(fields=("group", "request_fingerprint")),
        ]

    def __str__(self):
        return f"{self.group_id}:{self.idempotency_key}"


class SionPlanningRuleQuerySet(models.QuerySet):
    def effective_on(self, on_date=None):
        """Rules whose ``effective_from`` has been reached.

        NULL means "no date gate" (legacy behaviour, always effective).
        """
        from django.utils import timezone
        on_date = on_date or timezone.localdate()
        return self.filter(
            models.Q(effective_from__isnull=True) | models.Q(effective_from__lte=on_date)
        )


class SionPlanningRule(AuditModel):
    """Versioned, data-driven rule used to select SION planning lines.

    ``expression`` is interpreted only by the bounded evaluator in
    ``services.sion_rule_engine``; it is never evaluated as Python/SQL.
    Historical versions remain rows for auditability, while only active rules
    participate in planning.
    """
    sion = models.ForeignKey(
        "core.SionNormClassModel", on_delete=models.PROTECT,
        related_name="planning_rules", db_index=True,
    )
    stable_key = models.CharField(max_length=120, null=True, blank=True, db_index=True)
    execution_output = models.CharField(
        max_length=120, blank=True, default="",
        help_text="Legacy execution bucket supplied by the SION planning profile/UI.",
    )
    import_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT, null=True, blank=True,
        related_name="sion_planning_rules",
        help_text="Import item this rule plans (STANDARD strategy)",
    )
    name = models.CharField(max_length=255)
    version = models.PositiveIntegerField(default=1)
    expression = models.JSONField(default=dict)
    max_unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[MinValueValidator(DEC_0)],
    )
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES)
    priority = models.IntegerField(default=100, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    percentage_constraint = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
        help_text="Percentage cap for this input under the parent SION norm (e.g., 50.00 for E126 PKO)",
    )
    rule_type = models.CharField(
        max_length=50,
        choices=[
            ('PERCENTAGE_CAP', 'Master percentage cap'),
            ('SPLIT_BY_PERCENTAGE', 'Split by percentage'),
            ('QUANTITY_CAP', 'Quantity cap'),
        ],
        default='PERCENTAGE_CAP',
        help_text='Type of rule: master percentage cap or transaction split strategy'
    )
    rule_group_id = models.CharField(
        max_length=120,
        null=True,
        blank=True,
        db_index=True,
        help_text='Identifier for grouping related rules (e.g., "E126_50_50_split")'
    )
    strategy = models.CharField(
        max_length=30,
        choices=[
            ('STANDARD', 'Standard'),
            ('SPLIT_BY_UNIT_VALUE', 'Split by Unit Value'),
            ('SPLIT_BY_PERCENT', 'Split by %'),
        ],
        null=True,
        blank=True,
        db_index=True,
        help_text='Planning strategy for this rule (null = legacy dispatch path)',
    )
    cif_restriction_percentage = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
        help_text="Max CIF % of each matched import item's total CIF that can be planned "
                  "(debited + allotted). Allowed values: 2, 3, 5, 10, or NULL (no restriction).",
    )
    effective_from = models.DateField(
        null=True, blank=True, db_index=True,
        help_text="First date this rule participates in planning. NULL = no date gate (legacy).",
    )

    objects = SionPlanningRuleQuerySet.as_manager()

    class Meta:
        ordering = ("sion_id", "priority", "name", "-version")
        constraints = [
            models.UniqueConstraint(
                fields=("sion", "stable_key", "version"),
                condition=models.Q(stable_key__isnull=False),
                name="uniq_sion_rule_stable_key_version",
            ),
            models.UniqueConstraint(
                fields=("sion", "name", "version"),
                name="uniq_sion_planning_rule_version",
            ),
            models.CheckConstraint(
                condition=models.Q(max_unit_price__gte=DEC_0),
                name="sion_rule_nonnegative_max_price",
            ),
            models.UniqueConstraint(
                fields=("sion", "priority"), condition=models.Q(is_active=True),
                name="uniq_active_sion_rule_priority",
            ),
        ]
        indexes = [models.Index(fields=("sion", "is_active", "priority"))]

    def __str__(self):
        return f"{self.sion.norm_class}: {self.name} v{self.version}"


class SionPlanningUnitValueRow(AuditModel):
    """Unit-Value allocation row: one import item with min/max/preferred price band."""
    rule = models.ForeignKey(
        SionPlanningRule, on_delete=models.CASCADE, related_name="unit_value_rows"
    )
    import_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT, related_name="+"
    )
    min_unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[MinValueValidator(DEC_0)]
    )
    max_unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[MinValueValidator(DEC_0)]
    )
    preferred_unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[MinValueValidator(DEC_0)]
    )
    cif_restriction_percentage = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
        help_text="Max CIF % of this import item's total CIF that can be planned. "
                  "Allowed values: 2, 3, 5, 10, or NULL (inherit from rule).",
    )
    priority = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("rule_id", "priority", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("rule", "import_item"), name="uniq_unit_value_row_per_item"
            ),
            models.CheckConstraint(
                condition=models.Q(max_unit_price__gte=models.F("min_unit_price")),
                name="unit_value_max_gte_min",
            ),
            # Preferred price is an optional planning/output value.  Zero is
            # the established explicit sentinel for "no preferred price" and
            # is valid even where the row's matching price band starts above
            # zero.  Band membership applies to the input price, not this
            # optional output value.
            models.CheckConstraint(
                condition=models.Q(preferred_unit_price__gte=DEC_0),
                name="unit_value_preferred_non_negative",
            ),
        ]


class SionPlanningPercentageRow(AuditModel):
    """Percentage allocation row: one import item with percentage + unit price."""
    rule = models.ForeignKey(
        SionPlanningRule, on_delete=models.CASCADE, related_name="percentage_rows"
    )
    import_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT, related_name="+"
    )
    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
    )
    unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[MinValueValidator(DEC_0)]
    )
    max_quantity = models.DecimalField(
        max_digits=15, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(DEC_000)],
        help_text="Optional theoretical quantity ceiling applied after the percentage split.",
    )
    cif_restriction_percentage = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
        help_text="Max CIF % of this import item's total CIF that can be planned. "
                  "Allowed values: 2, 3, 5, 10, or NULL (inherit from rule).",
    )
    priority = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("rule_id", "priority", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("rule", "import_item"), name="uniq_percentage_row_per_item"
            ),
        ]


class SionInputAliasConfig(AuditModel):
    """Maps raw product names to canonical input codes for SION rules.

    Allows different norms/output items to classify products differently while
    maintaining a central definition of canonical input names and their aliases.
    """
    canonical_input_code = models.CharField(
        max_length=100, db_index=True,
        help_text="Canonical code (e.g., 'PKO', 'OLIVE_OIL', 'CHEESE', or custom for extended norms)"
    )
    alias_normalized = models.CharField(
        max_length=255, db_index=True, unique=True,
        help_text="Normalized alias for exact matching (uppercase, normalized whitespace)"
    )
    sion = models.ForeignKey(
        'core.SionNormClassModel', on_delete=models.CASCADE,
        null=True, blank=True, related_name='input_aliases',
        help_text="If set, this alias applies only to this SION norm"
    )
    output_item = models.ForeignKey(
        'core.ItemNameModel', on_delete=models.CASCADE,
        null=True, blank=True, related_name='sion_input_aliases',
        help_text="If set, this alias applies only to this output item within the SION"
    )
    source_description = models.TextField(
        blank=True,
        help_text="Source or reason for this mapping (e.g., 'From E126 specification')"
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ('canonical_input_code', 'alias_normalized')
        indexes = [
            models.Index(fields=('sion', 'output_item', 'canonical_input_code')),
            models.Index(fields=('sion', 'alias_normalized')),
            models.Index(fields=('alias_normalized', 'is_active')),
        ]

    def __str__(self):
        scope = ""
        if self.sion and self.output_item:
            scope = f" ({self.sion.norm_class}/{self.output_item.name})"
        elif self.sion:
            scope = f" ({self.sion.norm_class})"
        return f"{self.alias_normalized} → {self.canonical_input_code}{scope}"


PLANNING_ACTION_TYPES = (
    ("MATCH", "Match"), ("PRICE", "Price"), ("GROUP", "Group"),
    ("ALLOCATE", "Allocate"), ("SPLIT", "Split"),
    ("REBALANCE", "Rebalance"), ("ROUND", "Round"),
    ("MAP_OUTPUT", "Map output"),
)


def _validate_planning_json(value, label):
    """Reject executable/ambiguous configuration at the model boundary."""
    if not isinstance(value, dict):
        raise ValidationError(f"{label} must be a JSON object.")
    forbidden = {"python", "javascript", "sql", "eval", "exec", "script"}
    allowed_formula_ops = {
        "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "MIN", "MAX",
        "WEIGHTED_AVERAGE",
    }

    def walk(node):
        if isinstance(node, dict):
            for key, child in node.items():
                if str(key).lower() in forbidden:
                    raise ValidationError(f"Unsafe configuration key: {key}.")
                walk(child)
            if "operation" in node and str(node["operation"]).upper() not in allowed_formula_ops:
                raise ValidationError("Unsupported structured formula operation.")
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(value)


class SionPlanningProfile(AuditModel):
    """Versioned, SION-neutral description of how planning is executed."""
    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sion = models.ForeignKey(
        "core.SionNormClassModel", on_delete=models.PROTECT,
        related_name="planning_profiles",
    )
    stable_key = models.CharField(max_length=100, unique=True)
    strategy_type = models.CharField(max_length=50, default="ACTION_PIPELINE")
    config = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ("sion_id", "-is_active", "-version")
        constraints = [
            models.UniqueConstraint(
                fields=("sion",), condition=models.Q(is_active=True),
                name="uniq_active_sion_planning_profile",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="sion_profile_version_gte_1",
            ),
        ]

    admin_list_display = ("stable_key", "sion", "strategy_type", "version", "is_active", "modified_on")
    admin_search_fields = ("stable_key", "sion__norm_class")
    list_filter = ("strategy_type", "is_active")

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Profile config")
        has_active_actions = self.pk and self.actions.filter(is_active=True).exists()
        if self.is_active and not has_active_actions:
            raise ValidationError({"is_active": "An active profile requires an active action."})

    def __str__(self):
        return f"{self.sion.norm_class}: {self.stable_key} v{self.version}"


class SionPlanningAction(AuditModel):
    """One generic, ordered stage in a planning profile pipeline."""
    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    profile = models.ForeignKey(
        SionPlanningProfile, on_delete=models.PROTECT, related_name="actions",
    )
    stable_key = models.CharField(max_length=100)
    action_type = models.CharField(max_length=20, choices=PLANNING_ACTION_TYPES)
    priority = models.PositiveIntegerField(default=1)
    config = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("profile_id", "priority", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("profile", "stable_key"), name="uniq_profile_action_key",
            ),
            models.UniqueConstraint(
                fields=("profile", "priority"), condition=models.Q(is_active=True),
                name="uniq_active_profile_action_priority",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__gte=1), name="sion_action_priority_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="sion_action_version_gte_1",
            ),
        ]

    admin_list_display = ("stable_key", "profile", "action_type", "priority", "version", "is_active")
    admin_search_fields = ("stable_key", "profile__stable_key")
    list_filter = ("action_type", "is_active")

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Action config")

    def __str__(self):
        return f"{self.profile.stable_key}: {self.priority} {self.action_type}"


class SionPlanningOutputMapping(AuditModel):
    """Data-owned mapping from a match/rule to a canonical output item."""
    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    profile = models.ForeignKey(
        SionPlanningProfile, on_delete=models.PROTECT, related_name="output_mappings",
    )
    stable_key = models.CharField(max_length=100)
    source_rule = models.ForeignKey(
        SionPlanningRule, on_delete=models.PROTECT, related_name="output_mappings",
        null=True, blank=True,
    )
    output_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT,
        related_name="sion_planning_output_mappings", null=True, blank=True,
    )
    conversion_factor = models.DecimalField(
        max_digits=20, decimal_places=8, default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    rate = models.DecimalField(
        max_digits=20, decimal_places=8, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES)
    priority = models.PositiveIntegerField(default=1)
    config = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("profile_id", "priority", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("profile", "stable_key"), name="uniq_profile_output_mapping_key",
            ),
            models.CheckConstraint(
                condition=models.Q(conversion_factor__gte=0), name="sion_mapping_factor_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__isnull=True) | models.Q(rate__gte=0),
                name="sion_mapping_rate_nonnegative",
            ),
            models.UniqueConstraint(
                fields=("profile", "priority"), condition=models.Q(is_active=True),
                name="uniq_active_profile_mapping_priority",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__gte=1), name="sion_mapping_priority_gte_1",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="sion_mapping_version_gte_1",
            ),
        ]

    admin_list_display = (
        "stable_key", "profile", "output_item", "conversion_factor", "rate",
        "unit", "priority", "version", "is_active",
    )
    admin_search_fields = ("stable_key", "profile__stable_key", "output_item__name")
    list_filter = ("unit", "is_active")

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Output mapping config")
        if self.source_rule_id and self.profile_id and self.source_rule.sion_id != self.profile.sion_id:
            raise ValidationError({"source_rule": "Rule and profile must belong to the same SION."})


class SionPlanningRun(AuditModel):
    """Immutable configuration/result audit envelope for one planner execution."""
    STATUS_CHOICES = (
        ("PENDING", "Pending"), ("RUNNING", "Running"),
        ("COMPLETED", "Completed"), ("FAILED", "Failed"),
        ("SHADOW", "Shadow"),
    )
    run_uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    profile = models.ForeignKey(
        SionPlanningProfile, on_delete=models.PROTECT, related_name="runs",
    )
    sion = models.ForeignKey(
        "core.SionNormClassModel", on_delete=models.PROTECT,
        related_name="planning_runs",
    )
    profile_version = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="PENDING", db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    config_snapshot = models.JSONField(default=dict)
    result_summary = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_on",)
        indexes = [models.Index(fields=("sion", "status", "created_on"))]

    admin_list_display = (
        "run_uid", "sion", "profile", "profile_version", "status",
        "started_at", "completed_at",
    )
    admin_search_fields = ("run_uid", "profile__stable_key", "sion__norm_class")
    list_filter = ("status",)

    def clean(self):
        super().clean()
        _validate_planning_json(self.config_snapshot, "Config snapshot")
        _validate_planning_json(self.result_summary, "Result summary")
        if self.profile_id and self.sion_id and self.profile.sion_id != self.sion_id:
            raise ValidationError({"sion": "Run SION must match its profile SION."})
        if self.profile_id and self.profile_version != self.profile.version:
            raise ValidationError({"profile_version": "Profile version must match at run creation."})
        if self.completed_at and not self.started_at:
            raise ValidationError({"completed_at": "A completed run requires started_at."})


ALLOCATION_METHOD_CHOICES = (
    ("SINGLE_TARGET", "Single target"),
    ("MULTI_TARGET", "Multi target"),
    ("SIMULTANEOUS_QTY_CIF_ALLOCATION", "Simultaneous quantity/CIF allocation"),
    ("PERCENTAGE_SPLIT", "Percentage split"),
    ("VALUE_SPLIT", "Value split"),
    ("PRIORITY_WATERFALL", "Priority waterfall"),
    ("PROPORTIONAL_DISTRIBUTION", "Proportional distribution"),
    ("SOURCE_PRIORITY_DISTRIBUTION", "Source priority distribution"),
    ("MANUAL_DISTRIBUTION", "Manual distribution"),
    ("CAPPED_UNIT_PRICE_ALLOCATION", "Capped unit-price allocation"),
)

PERCENTAGE_BASIS_CHOICES = (
    ("INITIAL_TOTAL_IMPORT_QUANTITY", "Initial total import quantity"),
    ("INITIAL_ELIGIBLE_QUANTITY", "Initial eligible quantity"),
    ("AVAILABLE_QUANTITY", "Available quantity"),
    ("INITIAL_TOTAL_IMPORT_CIF", "Initial total import CIF"),
    ("AVAILABLE_BALANCE_CIF", "Available balance CIF"),
    ("CONFIGURED_VALUE_BASIS", "Configured value basis"),
)

SHORTFALL_BEHAVIOUR_CHOICES = (
    ("KEEP_UNALLOCATED", "Keep unallocated"),
    ("REDISTRIBUTE_TO_SELECTED_TARGET", "Redistribute to selected target"),
    ("CARRY_FORWARD_TO_NEXT_RULE", "Carry forward to next rule"),
    ("MANUAL_REVIEW", "Manual review"),
)

GROUP_DISTRIBUTION_CHOICES = (
    ("PROPORTIONAL_TO_INITIAL_QUANTITY", "Proportional to initial quantity"),
    ("PROPORTIONAL_TO_INITIAL_CIF", "Proportional to initial CIF"),
    ("SOURCE_PRIORITY", "Source priority"),
    ("MANUAL_QUANTITY", "Manual quantity"),
    ("MANUAL_PERCENTAGE", "Manual percentage"),
    ("APPROVED_CUSTOM_DISTRIBUTION_METHOD", "Approved custom distribution method"),
)


class ImportItemGroup(AuditModel):
    """Logical import-item group scoped to a licence and optional SION norm."""

    license = models.ForeignKey(
        "license.LicenseDetailsModel", on_delete=models.PROTECT,
        related_name="allocation_import_item_groups",
    )
    sion = models.ForeignKey(
        "core.SionNormClassModel", on_delete=models.PROTECT,
        related_name="allocation_import_item_groups", null=True, blank=True,
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    distribution_method = models.CharField(
        max_length=50,
        choices=GROUP_DISTRIBUTION_CHOICES,
        default="PROPORTIONAL_TO_INITIAL_QUANTITY",
    )
    priority = models.PositiveIntegerField(default=100, db_index=True)
    allocation_percentage = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True,
        validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))],
    )
    rate = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    max_rate = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    quantity_capacity = models.DecimalField(max_digits=15, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(DEC_000)])
    cif_capacity = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("license_id", "priority", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("license", "name"),
                condition=models.Q(is_active=True),
                name="uniq_active_import_item_group_name_per_license",
            ),
            models.CheckConstraint(
                condition=models.Q(priority__gte=1),
                name="import_item_group_priority_gte_1",
            ),
        ]
        indexes = [
            models.Index(fields=("license", "is_active", "priority")),
            models.Index(fields=("sion", "is_active")),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Import item group config")
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValidationError({"effective_to": "Effective-to date must be on or after effective-from date."})

    def __str__(self):
        return f"{self.license_id}: {self.name}"


class ImportItemGroupMember(AuditModel):
    """Membership preserves the original import item identity."""

    group = models.ForeignKey(ImportItemGroup, on_delete=models.CASCADE, related_name="members")
    import_item = models.ForeignKey(
        "license.LicenseImportItemsModel", on_delete=models.PROTECT,
        related_name="allocation_group_memberships",
    )
    priority = models.PositiveIntegerField(default=100)
    manual_quantity = models.DecimalField(max_digits=15, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(DEC_000)])
    manual_percentage = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True, validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))])
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("group_id", "priority", "import_item_id")
        constraints = [
            models.UniqueConstraint(
                fields=("group", "import_item"),
                condition=models.Q(is_active=True),
                name="uniq_active_import_item_group_member",
            ),
        ]

    def clean(self):
        super().clean()
        if self.group_id and self.import_item_id and self.group.license_id != self.import_item.license_id:
            raise ValidationError({"import_item": "Group members must belong to the same licence as the group."})


class LicenceAllocationConfiguration(AuditModel):
    """Editable draft and immutable published allocation configuration."""

    STATUS_DRAFT = "DRAFT"
    STATUS_PUBLISHED = "PUBLISHED"
    STATUS_ARCHIVED = "ARCHIVED"
    STATUS_CHOICES = (
        (STATUS_DRAFT, "Draft"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_ARCHIVED, "Archived"),
    )

    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    license = models.ForeignKey(
        "license.LicenseDetailsModel", on_delete=models.PROTECT,
        related_name="allocation_configurations",
    )
    sion = models.ForeignKey(
        "core.SionNormClassModel", on_delete=models.PROTECT,
        related_name="allocation_configurations", null=True, blank=True,
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    version = models.PositiveIntegerField(default=1)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL,
        related_name="published_allocation_configurations", null=True, blank=True,
    )
    allocation_method = models.CharField(max_length=50, choices=ALLOCATION_METHOD_CHOICES, default="PERCENTAGE_SPLIT")
    percentage_basis = models.CharField(max_length=50, choices=PERCENTAGE_BASIS_CHOICES, default="INITIAL_TOTAL_IMPORT_QUANTITY")
    shortfall_behaviour = models.CharField(max_length=50, choices=SHORTFALL_BEHAVIOUR_CHOICES, default="KEEP_UNALLOCATED")
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("license_id", "-version", "-created_on")
        constraints = [
            models.UniqueConstraint(fields=("license", "name", "version"), name="uniq_license_allocation_config_version"),
            models.UniqueConstraint(
                fields=("license", "name"),
                condition=models.Q(status="DRAFT"),
                name="uniq_draft_license_allocation_config_name",
            ),
            models.UniqueConstraint(
                fields=("license", "name"),
                condition=models.Q(status="PUBLISHED"),
                name="uniq_published_license_allocation_config_name",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="license_allocation_config_version_gte_1"),
        ]
        indexes = [
            models.Index(fields=("license", "status")),
            models.Index(fields=("sion", "status")),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Allocation configuration")
        if self.status == self.STATUS_PUBLISHED and not self.published_at:
            raise ValidationError({"published_at": "A published configuration requires a publication timestamp."})

    def save(self, *args, **kwargs):
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values("status").first()
            if previous and previous["status"] == self.STATUS_PUBLISHED:
                raise ValidationError("Published allocation configurations are immutable. Create a new draft.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.license_id}: {self.name} v{self.version}"


class AllocationTarget(AuditModel):
    """Configured target bucket for an allocation configuration."""

    configuration = models.ForeignKey(
        LicenceAllocationConfiguration, on_delete=models.CASCADE, related_name="targets",
    )
    target_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT,
        related_name="allocation_targets", null=True, blank=True,
    )
    target_group = models.ForeignKey(
        ImportItemGroup, on_delete=models.PROTECT,
        related_name="allocation_targets", null=True, blank=True,
    )
    name = models.CharField(max_length=255)
    priority = models.PositiveIntegerField(default=100)
    percentage = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True, validators=[MinValueValidator(DEC_0), MaxValueValidator(Decimal("100"))])
    unit_price = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    min_rate = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    max_rate = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    quantity_capacity = models.DecimalField(max_digits=15, decimal_places=3, null=True, blank=True, validators=[MinValueValidator(DEC_000)])
    cif_capacity = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    is_active = models.BooleanField(default=True, db_index=True)
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("configuration_id", "priority", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("configuration", "name"),
                condition=models.Q(is_active=True),
                name="uniq_active_allocation_target_name",
            ),
            models.CheckConstraint(
                condition=models.Q(target_item__isnull=False) | models.Q(target_group__isnull=False),
                name="allocation_target_has_item_or_group",
            ),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Allocation target config")
        if self.min_rate is not None and self.max_rate is not None and self.min_rate > self.max_rate:
            raise ValidationError({"min_rate": "Minimum rate cannot exceed maximum rate."})


class AllocationPriceBand(AuditModel):
    """Explicit price band for unit-price allocation configurations."""

    configuration = models.ForeignKey(
        LicenceAllocationConfiguration, on_delete=models.CASCADE, related_name="price_bands",
    )
    name = models.CharField(max_length=255)
    priority = models.PositiveIntegerField(default=100)
    minimum = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    maximum = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    include_minimum = models.BooleanField(default=True)
    include_maximum = models.BooleanField(default=False)
    target_rate = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    max_rate = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True, validators=[MinValueValidator(DEC_0)])
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("configuration_id", "priority", "pk")
        constraints = [
            models.UniqueConstraint(fields=("configuration", "name"), name="uniq_allocation_price_band_name"),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.config, "Allocation price band config")
        if self.minimum is not None and self.maximum is not None and self.minimum >= self.maximum:
            raise ValidationError({"maximum": "Band maximum must be greater than minimum."})


class AllocationRun(AuditModel):
    """Immutable run envelope for simulation or committed allocation output."""

    STATUS_CHOICES = (
        ("PENDING", "Pending"),
        ("RUNNING", "Running"),
        ("COMPLETED", "Completed"),
        ("FAILED", "Failed"),
        ("SIMULATION", "Simulation"),
    )
    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    configuration = models.ForeignKey(
        LicenceAllocationConfiguration, on_delete=models.PROTECT,
        related_name="runs",
    )
    license = models.ForeignKey(
        "license.LicenseDetailsModel", on_delete=models.PROTECT,
        related_name="allocation_runs",
    )
    sion = models.ForeignKey(
        "core.SionNormClassModel", on_delete=models.PROTECT,
        related_name="allocation_runs", null=True, blank=True,
    )
    configuration_version = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PENDING", db_index=True)
    is_simulation = models.BooleanField(default=False, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    input_snapshot = models.JSONField(default=dict)
    configuration_snapshot = models.JSONField(default=dict)
    result_summary = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("-created_on", "-pk")
        indexes = [
            models.Index(fields=("license", "status", "created_on")),
            models.Index(fields=("configuration", "configuration_version")),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.input_snapshot, "Allocation input snapshot")
        _validate_planning_json(self.configuration_snapshot, "Allocation configuration snapshot")
        _validate_planning_json(self.result_summary, "Allocation result summary")
        if self.configuration_id:
            if self.license_id and self.configuration.license_id != self.license_id:
                raise ValidationError({"license": "Run licence must match the configuration licence."})
            if self.configuration_version != self.configuration.version:
                raise ValidationError({"configuration_version": "Run version must match the configuration version."})


class AllocationDetail(AuditModel):
    """Persisted source-to-target allocation result."""

    run = models.ForeignKey(AllocationRun, on_delete=models.PROTECT, related_name="details")
    source_import_item = models.ForeignKey(
        "license.LicenseImportItemsModel", on_delete=models.PROTECT,
        related_name="allocation_source_details",
    )
    source_group = models.ForeignKey(
        ImportItemGroup, on_delete=models.PROTECT,
        related_name="allocation_source_details", null=True, blank=True,
    )
    target = models.ForeignKey(
        AllocationTarget, on_delete=models.PROTECT,
        related_name="allocation_details", null=True, blank=True,
    )
    target_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT,
        related_name="allocation_detail_targets", null=True, blank=True,
    )
    rule_reference = models.CharField(max_length=120, blank=True, default="")
    quantity = models.DecimalField(max_digits=15, decimal_places=3, validators=[MinValueValidator(DEC_000)])
    cif = models.DecimalField(max_digits=15, decimal_places=2, validators=[MinValueValidator(DEC_0)])
    actual_rate = models.DecimalField(max_digits=20, decimal_places=8, validators=[MinValueValidator(DEC_0)])
    unallocated_quantity = models.DecimalField(max_digits=15, decimal_places=3, default=DEC_000, validators=[MinValueValidator(DEC_000)])
    unallocated_cif = models.DecimalField(max_digits=15, decimal_places=2, default=DEC_0, validators=[MinValueValidator(DEC_0)])
    source_transaction = models.CharField(max_length=255, blank=True, default="")
    boe_item_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("run_id", "source_import_item_id", "target_id", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("run", "source_import_item", "target", "rule_reference", "source_transaction"),
                name="uniq_allocation_detail_source_target_rule",
            ),
        ]
        indexes = [
            models.Index(fields=("source_import_item", "run")),
            models.Index(fields=("target_item", "run")),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.metadata, "Allocation detail metadata")


class AllocationDetailBoeUtilisation(AuditModel):
    """Traceable BOE consumption of a committed allocation detail.

    This is provenance for universal allocation runs. It does not replace the
    existing BOE debit or allotment reconciliation ledgers, which remain the
    accounting authority.
    """

    allocation_detail = models.ForeignKey(
        AllocationDetail,
        on_delete=models.PROTECT,
        related_name="boe_utilisations",
    )
    boe_item = models.ForeignKey(
        "bill_of_entry.RowDetails",
        on_delete=models.SET_NULL,
        related_name="allocation_detail_utilisations",
        null=True,
        blank=True,
    )
    boe_item_snapshot_id = models.PositiveBigIntegerField(db_index=True)
    plan_line = models.ForeignKey(
        "license.LicenseItemPlan",
        on_delete=models.PROTECT,
        related_name="boe_utilisations",
    )
    source_import_item = models.ForeignKey(
        "license.LicenseImportItemsModel",
        on_delete=models.PROTECT,
        related_name="allocation_detail_boe_utilisations",
    )
    target_item = models.ForeignKey(
        "core.ItemNameModel",
        on_delete=models.PROTECT,
        related_name="allocation_detail_boe_utilisations",
        null=True,
        blank=True,
    )
    utilised_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        validators=[MinValueValidator(DEC_000)],
    )
    utilised_cif = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        validators=[MinValueValidator(DEC_0)],
    )
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("allocation_detail_id", "boe_item_id", "pk")
        constraints = [
            models.UniqueConstraint(fields=("allocation_detail", "boe_item_snapshot_id"), name="uniq_allocation_detail_boe_item"),
            models.UniqueConstraint(fields=("boe_item_snapshot_id",), name="uniq_boe_item_allocation_detail_utilisation"),
            models.CheckConstraint(
                condition=models.Q(utilised_quantity__gte=0) & models.Q(utilised_cif__gte=0),
                name="allocation_detail_boe_util_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=("source_import_item", "target_item")),
            models.Index(fields=("plan_line",)),
        ]

    def clean(self):
        super().clean()
        _validate_planning_json(self.metadata, "Allocation detail BOE utilisation metadata")
        if self.allocation_detail_id:
            if self.source_import_item_id and self.allocation_detail.source_import_item_id != self.source_import_item_id:
                raise ValidationError({"source_import_item": "BOE utilisation source item must match the allocation detail source item."})
            if self.target_item_id and self.allocation_detail.target_item_id != self.target_item_id:
                raise ValidationError({"target_item": "BOE utilisation target item must match the allocation detail target item."})

    def __str__(self):
        return f"AllocationDetailBoeUtilisation detail={self.allocation_detail_id} boe_item={self.boe_item_id}"


class GlobalPlanningJob(AuditModel):
    """One global Plan All / Plan Active run: progress counters, lock and permanent audit record.

    Rows are never reused or overwritten; each run is a new row. ``active_lock`` is unique and NULL when
    the job is finished, so the database itself allows at most one global run (either operation) at a time.
    """

    OP_PLAN_ALL = "PLAN_ALL"
    OP_PLAN_ACTIVE = "PLAN_ACTIVE"
    OPERATION_CHOICES = ((OP_PLAN_ALL, "Plan All"), (OP_PLAN_ACTIVE, "Plan Active"))
    STATUS_PENDING = "pending"
    STATUS_RUNNING = "running"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_COMPLETED_WITH_ERRORS = "completed_with_errors"
    STATUS_FAILED = "failed"
    STATUS_INTERRUPTED = "interrupted"
    STATUS_CHOICES = tuple((v, v.replace("_", " ").title()) for v in (
        STATUS_PENDING, STATUS_RUNNING, STATUS_SUCCEEDED, STATUS_COMPLETED_WITH_ERRORS, STATUS_FAILED, STATUS_INTERRUPTED,
    ))
    ACTIVE_STATUSES = (STATUS_PENDING, STATUS_RUNNING)
    LOCK_KEY = "GLOBAL_PLANNING"

    job_uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    operation = models.CharField(max_length=16, choices=OPERATION_CHOICES, db_index=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    requested_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    requested_by_username = models.CharField(max_length=150, blank=True, default="")
    criteria = models.JSONField(default=dict, blank=True)
    total = models.PositiveIntegerField(default=0)
    processed = models.PositiveIntegerField(default=0)
    successful = models.PositiveIntegerField(default=0)
    zero_balance = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_heartbeat = models.DateTimeField(null=True, blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True, default="")
    error_summary = models.JSONField(default=list, blank=True)
    active_lock = models.CharField(max_length=32, null=True, blank=True, unique=True)

    class Meta:
        ordering = ("-id",)


class GlobalPlanningJobItem(models.Model):
    """Outcome of one licence inside a global planning job (every in-scope licence has exactly one row)."""

    STATUS_PENDING = "pending"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_SKIPPED = "skipped"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = tuple((v, v.title()) for v in (STATUS_PENDING, STATUS_SUCCEEDED, STATUS_SKIPPED, STATUS_FAILED))

    job = models.ForeignKey(GlobalPlanningJob, on_delete=models.CASCADE, related_name="items")
    license_id = models.PositiveBigIntegerField(db_index=True)
    license_number = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    reason = models.CharField(max_length=64, blank=True, default="")
    zero_balance = models.BooleanField(default=False)
    replan_request_id = models.PositiveBigIntegerField(null=True, blank=True)
    error = models.TextField(blank=True, default="")
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("id",)
        constraints = [models.UniqueConstraint(fields=("job", "license_id"), name="uniq_global_plan_job_license")]
