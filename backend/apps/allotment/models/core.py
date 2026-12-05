# allotment/models.py
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, ROUND_UP
from typing import Optional

from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum, DecimalField, Value
from django.db.models.functions import Coalesce
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils.functional import cached_property

from apps.core.constants import (
    ROW_TYPE_CHOICES,
    DEC_0,
    DEC_000,
)

# Note: TYPE_CHOICES imported in case you want to use it in forms/serializers here

# Decimal helper
_D = Decimal


def _to_decimal(value, default: Decimal = DEC_0) -> Decimal:
    """Safely coerce value to Decimal."""
    if isinstance(value, Decimal):
        return value
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


# -----------------------------
# Allotment models
# -----------------------------
from apps.core.models import AuditModel


def remaining_allotment_value(required_value, allotted_value) -> Decimal:
    """max(required − allotted, 0) in exact Decimals (allotment remaining CIF FC)."""
    return max(_to_decimal(required_value, DEC_0) - _to_decimal(allotted_value, DEC_0), DEC_0)


class AllotmentModel(AuditModel):
    planning_target_item = models.ForeignKey("core.ItemNameModel", on_delete=models.PROTECT, null=True, blank=True, related_name="allotment_planning_targets", db_index=True)
    planning_mapping_status = models.CharField(max_length=32, default="UNMAPPED_AMBIGUOUS", db_index=True)
    planning_mapping_source = models.CharField(max_length=32, blank=True, default="")
    company = models.ForeignKey(
        "core.CompanyModel",
        related_name="company_allotments",
        on_delete=models.PROTECT,
    )
    type = models.CharField(max_length=2, choices=ROW_TYPE_CHOICES, default=ROW_TYPE_CHOICES[1][0])
    required_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    unit_value_per_unit = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    cif_fc = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
        null=True,
        blank=True,
    )
    cif_inr = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
        null=True,
        blank=True,
    )
    exchange_rate = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
        null=True,
        blank=True,
    )
    item_name = models.CharField(max_length=255)
    contact_person = models.CharField(max_length=255, null=True, blank=True)
    contact_number = models.CharField(max_length=255, null=True, blank=True)
    invoice = models.CharField(max_length=255, null=True, blank=True)
    estimated_arrival_date = models.DateField(null=True, blank=True)
    bl_detail = models.CharField(max_length=255, null=True, blank=True)
    port = models.ForeignKey(
        "core.PortModel",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="allotments",
    )
    related_company = models.ForeignKey(
        "core.CompanyModel",
        related_name="related_company",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    is_boe = models.BooleanField(default=False)
    is_allotted = models.BooleanField(default=False, help_text="True if DFIA licenses are allotted")
    is_approved = models.BooleanField(default=False, help_text="Indicates if the allotment has been approved")

    class Meta:
        ordering = ["estimated_arrival_date"]
        indexes = [
            models.Index(fields=['company', 'estimated_arrival_date']),
            models.Index(fields=['port', 'estimated_arrival_date']),
            models.Index(fields=['related_company']),
            models.Index(fields=['estimated_arrival_date']),
            models.Index(fields=['is_boe', 'is_allotted']),
            models.Index(fields=['type']),
            models.Index(fields=['invoice']),
        ]

    def __str__(self):
        return (
            f"{self.item_name} {self.company.name} "
            f"{self.invoice or ''} {self.required_quantity} "
            f"{self.estimated_arrival_date or ''}".strip()
        )

    def save(self, *args, **kwargs):
        """
        Auto-calculate fields before saving:
        1. If unit_value_per_unit and required_quantity provided, calculate cif_fc = unit_value_per_unit * required_quantity
        2. If cif_fc and required_quantity provided, calculate unit_value_per_unit = cif_fc / required_quantity
        3. If cif_fc and exchange_rate provided, calculate cif_inr = cif_fc * exchange_rate
        """
        unit_value = _to_decimal(self.unit_value_per_unit, DEC_0)
        required_qty = _to_decimal(self.required_quantity, DEC_0)
        cif_fc_val = _to_decimal(self.cif_fc, DEC_0)
        exchange_rate_val = _to_decimal(self.exchange_rate, DEC_0)

        # Priority 1: Calculate cif_fc from unit_value_per_unit and required_quantity
        if unit_value > DEC_0 and required_qty > DEC_0:
            self.cif_fc = (unit_value * required_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            cif_fc_val = self.cif_fc  # Update for next calculations
        # Priority 2: If cif_fc provided but unit_value not, calculate unit_value
        elif cif_fc_val > DEC_0 and required_qty > DEC_0 and unit_value == DEC_0:
            self.unit_value_per_unit = (cif_fc_val / required_qty).quantize(Decimal("0.001"), rounding=ROUND_UP)

        # Calculate cif_inr from cif_fc and exchange_rate (always recalculate if both present)
        cif_fc_val = _to_decimal(self.cif_fc, DEC_0)
        if cif_fc_val > DEC_0 and exchange_rate_val > DEC_0:
            self.cif_inr = (cif_fc_val * exchange_rate_val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        super().save(*args, **kwargs)

    @cached_property
    def required_value(self) -> Decimal:
        """Required value = required_quantity * unit_value_per_unit (with 2 decimal places)."""
        val = _to_decimal(self.required_quantity) * _to_decimal(self.unit_value_per_unit)
        return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @cached_property
    def dfia_list(self) -> str:
        """Comma-separated DFIA numbers for items linked to this allotment."""
        dfia_numbers = self.allotment_details.values_list("item__license__license_number", flat=True)
        return ", ".join(filter(None, dfia_numbers))

    @cached_property
    def balanced_quantity(self) -> Decimal:
        """
        Remaining required quantity = required_quantity - SUM(allotment_details.qty)
        Returns Decimal (never negative).
        """
        total_allocated = _to_decimal(
            self.allotment_details.aggregate(
                total=Coalesce(Sum("qty"), Value(DEC_000), output_field=DecimalField())
            )["total"],
            DEC_000,
        )
        remaining = _to_decimal(self.required_quantity, DEC_000) - total_allocated
        return remaining if remaining >= DEC_000 else DEC_000

    @cached_property
    def balanced_value(self) -> Decimal:
        """Remaining allotment CIF (FC) = max(required_value - allotted_value, 0).

        Read-only display of the same ceiling ``allocate-items`` enforces
        (``views_actions._allocate_items_atomic``: "remaining allotment CIF").
        """
        return remaining_allotment_value(self.required_value, self.allotted_value)

    @cached_property
    def alloted_quantity(self) -> Decimal:
        """Total quantity allocated to this allotment (Decimal)."""
        total = _to_decimal(
            self.allotment_details.aggregate(
                total=Coalesce(Sum("qty"), Value(DEC_000), output_field=DecimalField())
            )["total"],
            DEC_000,
        )
        return total

    @cached_property
    def allotted_value(self) -> Decimal:
        """Total CIF (fc) value allocated to this allotment (Decimal)."""
        total = _to_decimal(
            self.allotment_details.aggregate(
                total=Coalesce(Sum("cif_fc"), Value(DEC_0), output_field=DecimalField())
            )["total"],
            DEC_0,
        )
        return total


class AllotmentActionRequest(AuditModel):
    """Durable idempotency ledger for consequential allotment actions."""

    ACTION_ALLOCATE_ITEMS = "ALLOCATE_ITEMS"

    allotment = models.ForeignKey(
        "allotment.AllotmentModel",
        on_delete=models.CASCADE,
        related_name="action_requests",
    )
    action = models.CharField(max_length=64, default=ACTION_ALLOCATE_ITEMS, db_index=True)
    idempotency_key = models.CharField(max_length=128)
    request_fingerprint = models.CharField(max_length=64)
    response_payload = models.JSONField(default=dict, blank=True)
    response_status = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["allotment", "action", "idempotency_key"],
                name="uniq_allotment_action_idempotency_key",
            ),
        ]
        indexes = [
            models.Index(fields=["allotment", "action", "idempotency_key"], name="allot_action_idem_lookup_idx"),
        ]

    def __str__(self):
        return f"{self.allotment_id}:{self.action}:{self.idempotency_key}"


class AllotmentItems(AuditModel):
    child_membership = models.ForeignKey(
        "core.ItemNameChildMembership", on_delete=models.PROTECT, null=True, blank=True,
        related_name="allotment_rows",
    )
    item = models.ForeignKey(
        "license.LicenseImportItemsModel",
        on_delete=models.CASCADE,
        related_name="allotment_details",
        null=True,
        blank=True,
        db_index=True,   # Fix #7: enables fast item__license_id__in batch lookup
    )
    allotment = models.ForeignKey(
        "allotment.AllotmentModel",
        on_delete=models.CASCADE,
        related_name="allotment_details",
        null=True,
        blank=True,
        db_index=True,   # Fix #7: enables fast allotment__is_allotted JOIN filter
    )
    cif_inr = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    cif_fc = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    qty = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    is_boe = models.BooleanField(default=False)

    # The balance authority used at creation time is an audit fact.  It must
    # never be reconstructed from a description, CIF amount, or later plan.
    allocation_basis = models.CharField(
        max_length=10,
        choices=[('ACTUAL', 'Actual'), ('PLAN', 'Plan')],
        default='ACTUAL',
        db_index=True,
    )
    # Search mode is distinct from the legal balance authority.  Keeping both
    # values on the allocation makes an audit record explain *how* a licence
    # was found as well as which position constrained the write.
    search_mode = models.CharField(
        max_length=10,
        choices=[('ACTUAL', 'Actual'), ('PLAN', 'Plan')],
        default='ACTUAL',
        db_index=True,
    )
    planning_target_item = models.ForeignKey(
        'core.ItemNameModel', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='allotment_allocations_following_plan',
    )
    plan_line = models.ForeignKey(
        'license.LicenseItemPlan', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='allotment_allocations',
    )
    # Legacy PLAN-debit dimensions survive replacement of projected plans.
    # Committed allocation plans preserve their exact plan_line relationship.
    planning_sion_key = models.CharField(max_length=128, blank=True, default='', db_index=True)
    effective_unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )

    # Allocation lifecycle (Phase A.1)
    status = models.CharField(
        max_length=20,
        choices=[
            ('CREATED', 'Created'),
            ('RELEASED', 'Released'),
            ('REACTIVATED', 'Reactivated'),
            ('COMPLETED', 'Completed'),
        ],
        default='CREATED',
        db_index=True,
    )

    # Release tracking
    released_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_0,
        null=True,
        blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    released_date = models.DateTimeField(null=True, blank=True)
    release_reason = models.CharField(max_length=500, null=True, blank=True)

    # Reactivation tracking
    reactivated_quantity = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_0,
        null=True,
        blank=True,
        validators=[MinValueValidator(DEC_0)],
    )
    reactivated_date = models.DateTimeField(null=True, blank=True)
    reactivated_from_company = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text='Audit label of previous company (if changed during reactivation)',
    )

    # Version history
    previous_version = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='next_version',
    )

    class Meta:
        ordering = ["qty"]
        constraints = [
            models.UniqueConstraint(
                fields=["item", "allotment", "allocation_basis", "planning_target_item"],
                condition=models.Q(planning_target_item__isnull=False),
                name="allotment_unique_stable_plan_identity",
            ),
            models.UniqueConstraint(
                fields=["item", "allotment", "allocation_basis"],
                condition=models.Q(planning_target_item__isnull=True),
                name="allotment_unique_item_without_plan_line",
            ),
        ]
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['allotment', 'status']),
            models.Index(
                fields=['allotment', 'item', 'allocation_basis', 'planning_target_item'],
                name='allotment_stable_identity_idx',
            ),
        ]

    def __str__(self):
        return getattr(self.item, "description", "Unknown Item")

    @property
    def is_released(self):
        return self.status in ['RELEASED', 'COMPLETED']

    @property
    def is_reactivated(self):
        return self.status == 'REACTIVATED'

    # `item` is nullable on this model, so every walk through self.item.license
    # must short-circuit on a missing item or license. Bare
    # `getattr(self.item.license, ...)` evaluates `self.item.license` BEFORE
    # getattr's default kicks in, so it crashes whenever item is None.
    @property
    def _license(self):
        item = self.item
        return getattr(item, "license", None) if item is not None else None

    @cached_property
    def serial_number(self) -> Optional[str]:
        return getattr(self.item, "serial_number", None)

    @cached_property
    def ledger(self):
        return getattr(self._license, "ledger_date", None)

    @cached_property
    def product_description(self) -> str:
        return getattr(self.item, "description", "")

    @cached_property
    def license_number(self) -> Optional[str]:
        return getattr(self._license, "license_number", None)

    @cached_property
    def license_date(self):
        return getattr(self._license, "license_date", None)

    @cached_property
    def exporter(self):
        return getattr(self._license, "exporter", None)

    @cached_property
    def hs_code(self) -> Optional[str]:
        """Get HS code from the license import item"""
        if self.item and hasattr(self.item, 'hs_code') and self.item.hs_code:
            return self.item.hs_code.hs_code
        return None

    @cached_property
    def license_expiry(self):
        return getattr(self._license, "license_expiry_date", None)

    @cached_property
    def registration_number(self) -> Optional[str]:
        return getattr(self._license, "registration_number", None)

    @cached_property
    def registration_date(self):
        return getattr(self._license, "registration_date", None)

    @cached_property
    def notification_number(self) -> Optional[str]:
        lic = self._license
        if not lic or not getattr(lic, "notification_number_id", None):
            return None
        return lic.notification_number.code

    @cached_property
    def file_number(self) -> Optional[str]:
        return getattr(self._license, "file_number", None)

    @cached_property
    def port_code(self):
        return getattr(self._license, "port", None)

    @cached_property
    def get_delete_url(self) -> str:
        # Legacy template-view URL; this property is unused by the SPA — returns REST path instead.
        return f"/api/allotments/{self.allotment_id}/items/{self.pk}/"


# -----------------------------
# Signals — Stock Update
# -----------------------------
def _update_balance_sync(item_id: int) -> None:
    """Update balance values synchronously (faster than Celery task)."""
    try:
        from apps.license.models import LicenseImportItemsModel
        from apps.core.scripts.calculate_balance import update_balance_values

        item = LicenseImportItemsModel.objects.get(id=item_id)
        update_balance_values(item)
    except Exception:
        # The allocation itself is already committed when this on-commit hook
        # runs.  Keep that command durable, but never hide a failed projection
        # refresh: a stale source-row quantity would be offered again by the
        # candidate API and can mislead an operator.
        import logging
        logging.getLogger(__name__).exception("Failed to refresh allotment source-row balance", extra={"item_id": item_id})


@receiver(post_save, sender=AllotmentItems, dispatch_uid="update_stock")
def update_stock(sender, instance, **kwargs):
    """Update stock balance synchronously after save."""
    item = instance.item
    if not item:
        return

    # Update immediately instead of scheduling a task
    def _job():
        _update_balance_sync(item.id)

    try:
        transaction.on_commit(_job)
    except Exception:
        # fallback immediate invocation in environments without on_commit
        _job()


@receiver(post_delete, sender=AllotmentItems)
def delete_stock(sender, instance, **kwargs):
    """Update stock balance synchronously after delete."""
    item = instance.item
    if not item:
        return

    # Update immediately instead of scheduling a task
    def _job():
        _update_balance_sync(item.id)

    try:
        transaction.on_commit(_job)
    except Exception:
        # fallback immediate invocation in environments without on_commit
        _job()


@receiver(post_save, sender=AllotmentItems)
@receiver(post_delete, sender=AllotmentItems)
def invalidate_linked_allotment_pivot(sender, instance, using, **kwargs):
    if instance.plan_line_id and not kwargs.get("raw"):
        from apps.core.cache_utils import invalidate_item_pivot_on_commit

        invalidate_item_pivot_on_commit(using=using)
