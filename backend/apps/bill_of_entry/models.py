# bill_of_entry/models.py
from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, DivisionByZero

logger = logging.getLogger(__name__)

from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum, DecimalField, Value
from django.db.models.functions import Coalesce
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils.functional import cached_property

from apps.core.constants import (
    TYPE_CHOICES,
    ROW_TYPE_CHOICES,
    DEC_0,
    DEC_000,
)
from apps.core.models import AuditModel, CompanyModel

# Locally-used decimal for 4 dp exchange rates
DEC_EX_0 = Decimal("0.0000")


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
# Bill of Entry Model
# -----------------------------

# Sentinel `invoice_no` value marking a BOE as belonging to a previous
# licence owner ("Hidden BOE") — see `apps.bill_of_entry.services.
# boe_service.hide_boe`/`restore_boe` and `apps.license.services.
# balance_calculator.exclude_hidden`. Deliberately reuses the existing
# `invoice_no` field rather than a new column: no schema addition, and
# the marker is BOE-level (every RowDetails row on this BOE, across every
# licence it touches, is excluded uniformly) — see `hide_boe`'s docstring
# for the cross-licence scoping this implies.
OTH_INVOICE_MARKER = "OTH"


def annotate_and_exclude_hidden(queryset, boe_field="", hidden_only=False):
    """
    Exclude rows whose BOE is GENUINELY hidden — i.e. `invoice_no ==
    OTH_INVOICE_MARKER` AND the BOE's own most recent HIDE_BOE/RESTORE_BOE
    `ReconciliationLog` entry is a HIDE_BOE. Pass `hidden_only=True` to
    invert this and get ONLY the genuinely-hidden rows instead (e.g. to
    sum up "how much CIF is hidden" rather than excluding it).

    `invoice_no == "OTH"` alone is NOT reliable as a hidden-BOE signal:
    real production data has ~35-40% of ALL bills of entry already
    carrying "OTH" as ordinary, unrelated free-text invoice data that
    predates this feature entirely (confirmed against the dev DB: 309 of
    788 real BOEs). Treating every such BOE as hidden would silently drop
    a huge fraction of real debits from every balance/financial
    calculation. The audit trail `hide_boe`/`restore_boe` (via
    `_apply_hide`/`_apply_restore` in `apps.bill_of_entry.services.
    boe_service`) already writes on every genuine hide/restore is the one
    thing that can tell a real hide apart from a coincidental string
    match — a BOE is only "currently hidden" if its LATEST such log entry
    is a HIDE_BOE (a later RESTORE_BOE, or no log at all, means the "OTH"
    value is unrelated legacy data and the BOE must stay fully visible).

    This is a `Subquery`-backed exclusion, not a Python-side filter, so it
    composes into any queryset the exact same way the old bare
    `.exclude(invoice_no=OTH_INVOICE_MARKER)` did — one extra correlated
    subquery per row, no N+1, no second query round-trip.

    Args:
        queryset: a queryset of `BillOfEntryModel` (or anything with a FK
            path to it).
        boe_field: the field path to `BillOfEntryModel` on `queryset`'s
            model — `""` when `queryset` IS `BillOfEntryModel` itself
            (e.g. `apps.bill_of_entry.views.boe`'s `available_for_trade`
            filter), or e.g. `"bill_of_entry"` when it's a related model
            (e.g. `RowDetails`, whose FK is `bill_of_entry`).
        hidden_only: return only genuinely-hidden rows instead of
            excluding them.

    Returns:
        `queryset` with genuinely-hidden rows excluded (or, if
        `hidden_only=True`, containing ONLY genuinely-hidden rows).
    """
    from django.db.models import BooleanField, Case, OuterRef, Q, Subquery, Value, When

    from apps.reconciliation.models import ReconciliationLog

    prefix = f"{boe_field}__" if boe_field else ""
    boe_id_field = f"{boe_field}_id" if boe_field else "id"
    invoice_no_field = f"{prefix}invoice_no"

    latest_hide_restore = (
        ReconciliationLog.objects
        .filter(
            bill_of_entry_id=OuterRef(boe_id_field),
            action__in=[ReconciliationLog.ACTION_HIDE_BOE, ReconciliationLog.ACTION_RESTORE_BOE],
        )
        .order_by("-created_on")
        .values("action")[:1]
    )
    # `_latest_hide_restore` is NULL for any BOE with no matching log at
    # all (the common case — most BOEs were never hidden). Comparing NULL
    # to a value in SQL yields NULL/UNKNOWN, not False — so negating that
    # comparison directly in `.exclude(is_hidden_q)` would ALSO evaluate
    # to NULL/UNKNOWN for those rows, and Django's `.exclude()` (`WHERE
    # NOT (...)`) then silently drops them from the result too, the exact
    # opposite of "not hidden, so keep it". Wrapping the whole hidden
    # check in `Case`/`When` with an explicit `default=False` collapses
    # NULL to a real, definite boolean BEFORE any negation happens, so
    # `.filter(_is_genuinely_hidden=False)` (used for both directions
    # below, never `.exclude()`) is unambiguous either way.
    is_hidden_case = Case(
        When(
            Q(**{invoice_no_field: OTH_INVOICE_MARKER}) & Q(_latest_hide_restore=ReconciliationLog.ACTION_HIDE_BOE),
            then=Value(True),
        ),
        default=Value(False),
        output_field=BooleanField(),
    )
    annotated = (
        queryset
        .annotate(_latest_hide_restore=Subquery(latest_hide_restore))
        .annotate(_is_genuinely_hidden=is_hidden_case)
    )
    return annotated.filter(_is_genuinely_hidden=hidden_only)


def genuinely_hidden_boe_ids(boe_ids=None) -> set:
    """
    Python-side sibling of `annotate_and_exclude_hidden` for call sites
    that need a plain `set` of hidden BOE ids rather than a queryset
    filter (e.g. row-level "is this BOE hidden" checks after the rows are
    already fetched). See that function's docstring for the OTH-collision
    rationale — identical logic, just returning ids instead of filtering.

    Args:
        boe_ids: optional iterable to scope the check to (avoids scanning
            every OTH-marked BOE in the database when the caller already
            knows which ones it cares about).

    Returns:
        `set` of `BillOfEntryModel` ids that are currently, genuinely
        hidden.
    """
    from apps.reconciliation.models import ReconciliationLog

    qs = BillOfEntryModel.objects.filter(invoice_no=OTH_INVOICE_MARKER)
    if boe_ids is not None:
        qs = qs.filter(id__in=list(boe_ids))
    candidate_ids = list(qs.values_list("id", flat=True))
    if not candidate_ids:
        return set()

    logs = (
        ReconciliationLog.objects
        .filter(
            bill_of_entry_id__in=candidate_ids,
            action__in=[ReconciliationLog.ACTION_HIDE_BOE, ReconciliationLog.ACTION_RESTORE_BOE],
        )
        .order_by("bill_of_entry_id", "-created_on")
        .values_list("bill_of_entry_id", "action")
    )
    latest_action: dict = {}
    for boe_id, action in logs:
        latest_action.setdefault(boe_id, action)
    return {boe_id for boe_id, action in latest_action.items() if action == ReconciliationLog.ACTION_HIDE_BOE}


class BillOfEntryModel(AuditModel):
    planning_target_item = models.ForeignKey("core.ItemNameModel", on_delete=models.PROTECT, null=True, blank=True, related_name="boe_planning_targets", db_index=True)
    planning_mapping_status = models.CharField(max_length=32, default="UNMAPPED_AMBIGUOUS", db_index=True)
    planning_mapping_source = models.CharField(max_length=32, blank=True, default="")
    company = models.ForeignKey(
        CompanyModel,
        related_name="bill_of_entry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    bill_of_entry_number = models.CharField(max_length=25)
    bill_of_entry_date = models.DateField(null=True, blank=True)
    port = models.ForeignKey(
        "core.PortModel",
        on_delete=models.PROTECT,
        related_name="boe_port",
        null=True,
        blank=True,
    )
    exchange_rate = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        default=DEC_EX_0,
        validators=[MinValueValidator(DEC_EX_0)],
    )
    product_name = models.CharField(max_length=255, default="")
    allotment = models.ManyToManyField(
        "allotment.AllotmentModel",
        related_name="bill_of_entry",
        blank=True,
    )
    invoice_no = models.CharField(max_length=255, null=True, blank=True)
    invoice_date = models.DateField(null=True, blank=True)
    is_fetch = models.BooleanField(default=False)
    boe_pdf_copy = models.FileField(
        upload_to='boe_copies/',
        null=True,
        blank=True,
        help_text="Original ICEGATE BOE PDF uploaded during Fetch",
    )
    failed = models.IntegerField(default=0)
    appraisement = models.CharField(max_length=255, null=True, blank=True)
    ooc_date = models.CharField(max_length=255, null=True, blank=True)
    cha = models.CharField(max_length=255, null=True, blank=True)
    comments = models.TextField(null=True, blank=True)

    admin_search_fields = ["bill_of_entry_number"]

    class Meta:
        unique_together = ("bill_of_entry_number", "bill_of_entry_date")
        ordering = ("-bill_of_entry_date",)
        verbose_name = "Bill of Entry"
        verbose_name_plural = "Bills of Entry"
        indexes = [
            models.Index(fields=['bill_of_entry_number']),
            models.Index(fields=['company', 'bill_of_entry_date']),
            models.Index(fields=['port', 'bill_of_entry_date']),
            models.Index(fields=['bill_of_entry_date']),
            models.Index(fields=['invoice_no', 'invoice_date']),
            models.Index(fields=['is_fetch']),
            models.Index(fields=['product_name']),
        ]

    def __str__(self):
        return self.bill_of_entry_number

    def save(self, *args, **kwargs):
        """Recalculate exchange rate from row totals when the BOE already has rows (pk exists).
        Only updates the rate when the newly-computed value differs by more than 1 from the
        current value, preventing spurious writes and infinite-loop risk.
        """
        if self.pk:
            # Rows are queryable only after the BOE is persisted
            try:
                total_fc = self.get_total_fc
                total_inr = self.get_total_inr
                if total_fc > DEC_0:
                    new_ex = (total_inr / total_fc).quantize(DEC_EX_0)
                    current = _to_decimal(self.exchange_rate, DEC_EX_0)
                    if abs(new_ex - current) > Decimal("1"):
                        self.exchange_rate = new_ex
            except (DivisionByZero, ZeroDivisionError, TypeError, InvalidOperation):
                pass
        else:
            # New record with no rows yet — default to zero if unset
            if not self.exchange_rate:
                self.exchange_rate = DEC_EX_0
        super().save(*args, **kwargs)

    @cached_property
    def get_absolute_url(self) -> str:
        return reverse("bill_of_entry:bill-of-entries-detail", kwargs={"pk": self.pk})

    # --- Computed properties ---
    @cached_property
    def item_details_cached(self):
        return self.item_details.all()

    @cached_property
    def get_total_inr(self) -> Decimal:
        total = self.item_details_cached.aggregate(
            total=Coalesce(Sum("cif_inr"), Value(DEC_0), output_field=DecimalField())
        )["total"]
        return _to_decimal(total, DEC_0).quantize(DEC_0)

    @cached_property
    def get_total_fc(self) -> Decimal:
        total = self.item_details_cached.aggregate(
            total=Coalesce(Sum("cif_fc"), Value(DEC_0), output_field=DecimalField())
        )["total"]
        return _to_decimal(total, DEC_0).quantize(DEC_0)

    @cached_property
    def get_total_quantity(self) -> Decimal:
        total = self.item_details_cached.aggregate(
            total=Coalesce(Sum("qty"), Value(DEC_000), output_field=DecimalField())
        )["total"]
        return _to_decimal(total, DEC_000).quantize(DEC_000)

    @cached_property
    def get_licenses(self) -> str:
        return ", ".join(
            item.sr_number.license.license_number
            for item in self.item_details_cached
            if getattr(item.sr_number, "license", None)
        )

    @cached_property
    def get_unit_price(self) -> Decimal:
        total_qty = self.get_total_quantity
        if total_qty > DEC_000:
            try:
                up = (self.get_total_fc / total_qty).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                return _to_decimal(up, DEC_000)
            except (DivisionByZero, ZeroDivisionError, InvalidOperation):
                return DEC_000
        return DEC_000

    @cached_property
    def get_exchange_rate(self) -> Decimal:
        total_fc = self.get_total_fc
        if total_fc > DEC_0:
            try:
                ex = (self.get_total_inr / total_fc).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                return _to_decimal(ex, DEC_0)
            except (DivisionByZero, ZeroDivisionError, InvalidOperation):
                return DEC_0
        return DEC_0

    def generate_product_name_from_items(self) -> str:
        """
        Generate product_name from item_details -> sr_number -> items names.
        If item name is "Unknown Product" or no items linked, uses sr_number description instead.
        Returns unique item names joined by ' or ' (preserving order).
        Truncates to 255 characters if needed (product_name field max_length).
        If no items found, returns empty string.
        """
        item_names = []
        seen = set()

        for item_detail in self.item_details.select_related('sr_number').prefetch_related('sr_number__items').all():
            if item_detail.sr_number:
                # Get all item names from the M2M relationship
                sr_items = item_detail.sr_number.items.all()

                if not sr_items.exists():
                    # No items linked - use description from sr_number
                    if item_detail.sr_number.description and item_detail.sr_number.description not in seen:
                        seen.add(item_detail.sr_number.description)
                        item_names.append(item_detail.sr_number.description)
                else:
                    for item in sr_items:
                        if item.name:
                            # If item name is "Unknown Product", use description instead
                            if item.name.strip().upper() == "UNKNOWN PRODUCT":
                                if item_detail.sr_number.description and item_detail.sr_number.description not in seen:
                                    seen.add(item_detail.sr_number.description)
                                    item_names.append(item_detail.sr_number.description)
                            elif item.name not in seen:
                                seen.add(item.name)
                                item_names.append(item.name)

        result = ' or '.join(item_names) if list(set(item_names)) else ""

        # Truncate to 255 characters if needed (database field max_length)
        if len(result) > 255:
            result = result[:252] + '...'

        return result


# -----------------------------
# Row Details
# -----------------------------
class RowDetails(AuditModel):
    child_membership = models.ForeignKey(
        "core.ItemNameChildMembership", on_delete=models.PROTECT, null=True, blank=True,
        related_name="boe_rows",
    )
    attributed_sub_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT, null=True, blank=True,
        related_name="attributed_boe_rows",
    )
    sub_item_attribution_exception = models.CharField(max_length=32, blank=True, default="")
    bill_of_entry = models.ForeignKey(
        BillOfEntryModel,
        on_delete=models.CASCADE,
        related_name="item_details",
        null=True,
        blank=True,
    )
    row_type = models.CharField(max_length=2, choices=ROW_TYPE_CHOICES, default=ROW_TYPE_CHOICES[1][0])
    sr_number = models.ForeignKey(
        "license.LicenseImportItemsModel",
        on_delete=models.CASCADE,
        related_name="item_details",
    )
    transaction_type = models.CharField(max_length=2, choices=TYPE_CHOICES, default=TYPE_CHOICES[1][0])
    cif_inr = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    cif_fc = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_0,
        validators=[MinValueValidator(DEC_0)],
    )
    qty = models.DecimalField(
        max_digits=15,
        decimal_places=3,
        default=DEC_000,
        validators=[MinValueValidator(DEC_000)],
    )
    is_frozen = models.BooleanField(
        default=False,
        help_text="Set to True when this row is created/updated from a ledger upload. Frozen rows cannot be edited from the frontend.",
    )
    is_dispute = models.BooleanField(
        default=False,
        help_text="Flagged when this BOE row is missing from the latest ledger upload. Shown in red for manual review.",
    )

    admin_search_fields = (
        "sr_number__license__license_number",
        "bill_of_entry__bill_of_entry_number",
    )

    class Meta:
        ordering = ["transaction_type", "bill_of_entry__bill_of_entry_date"]
        unique_together = ("bill_of_entry", "sr_number", "transaction_type")
        verbose_name = "Item Detail"
        verbose_name_plural = "Item Details"

    def save(self, *args, **kwargs):
        # Frozen rows can only be modified by the ledger upload (which uses bulk_create/bulk_update).
        # Any regular save() on a frozen row is silently blocked.
        if self.pk:
            try:
                if RowDetails.objects.filter(pk=self.pk, is_frozen=True).exists():
                    return
            except Exception as e:
                logger.warning("Could not check frozen status for RowDetails pk=%s: %s", self.pk, e)
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.sr_number)


# -----------------------------
# Signals for stock updates
# -----------------------------
from django.db.models.signals import pre_save  # noqa: E402  (kept inside the signal section)

# Attribute names set on a RowDetails instance by `capture_previous_row_relationship`
# (pre_save) and read by the post_save refresh triggers here and in
# apps.license.signals.update_license_on_boe_item_change (owner decision D5).
PREVIOUS_SR_NUMBER_ATTR = "_previous_sr_number_id"
PREVIOUS_LICENSE_ATTR = "_previous_sr_license_id"


def _schedule(job) -> None:
    try:
        transaction.on_commit(job)
    except Exception as e:
        logger.debug("on_commit not available, invoking balance update immediately: %s", e)
        job()


@receiver(pre_save, sender=RowDetails, dispatch_uid="capture_previous_row_relationship")
def capture_previous_row_relationship(sender, instance, raw=False, update_fields=None, **kwargs):
    """D5: remember the row's stored licence item/licence BEFORE the save so the
    post_save triggers can also refresh the OLD item and OLD licence when the
    row is moved. Reads the DB value (not an in-memory snapshot). Skipped for
    new rows, fixture loads, and saves whose update_fields exclude sr_number."""
    setattr(instance, PREVIOUS_SR_NUMBER_ATTR, None)
    setattr(instance, PREVIOUS_LICENSE_ATTR, None)
    if raw or instance._state.adding or not instance.pk:
        return
    if update_fields is not None and not ({"sr_number", "sr_number_id"} & set(update_fields)):
        return
    try:
        previous = (
            RowDetails.objects.filter(pk=instance.pk)
            .values_list("sr_number_id", "sr_number__license_id")
            .first()
        )
    except Exception as e:
        logger.warning("Could not read previous sr_number for RowDetails pk=%s: %s", instance.pk, e)
        return
    if previous is None or previous[0] == instance.sr_number_id:
        return
    setattr(instance, PREVIOUS_SR_NUMBER_ATTR, previous[0])
    setattr(instance, PREVIOUS_LICENSE_ATTR, previous[1])


def _update_balance_sync(item_id: int) -> None:
    """Update balance values synchronously (faster than Celery task)."""
    try:
        from apps.license.models import LicenseImportItemsModel
        from apps.core.scripts.calculate_balance import update_balance_values

        item = LicenseImportItemsModel.objects.get(id=item_id)
        update_balance_values(item)
    except LicenseImportItemsModel.DoesNotExist:
        logger.warning("_update_balance_sync: item_id=%s no longer exists", item_id)
    except Exception as e:
        logger.exception("_update_balance_sync failed for item_id=%s: %s", item_id, e)


@receiver(post_save, sender=RowDetails, dispatch_uid="update_stock_on_save")
def update_stock(sender, instance, **kwargs):
    """Update stock balance after commit for the row's item and, when the row
    was moved to another item (D5), for the previous item as well."""
    item_ids = []
    if instance.sr_number_id:
        item_ids.append(instance.sr_number_id)
    previous_item_id = getattr(instance, PREVIOUS_SR_NUMBER_ATTR, None)
    if previous_item_id and previous_item_id not in item_ids:
        item_ids.append(previous_item_id)
    if not item_ids:
        return

    def _job():
        for item_id in item_ids:
            _update_balance_sync(item_id)

    _schedule(_job)


@receiver(post_delete, sender=RowDetails)
def delete_stock(sender, instance, **kwargs):
    """Update stock balance synchronously after delete."""
    item = instance.sr_number
    if not item:
        return

    # Update immediately instead of scheduling a task
    def _job():
        _update_balance_sync(item.id)

    try:
        transaction.on_commit(_job)
    except Exception as e:
        logger.debug("on_commit not available, invoking balance update immediately: %s", e)
        _job()


@receiver(post_delete, sender=RowDetails, dispatch_uid="clear_allocation_detail_boe_utilisation_on_delete")
def clear_allocation_detail_boe_utilisation_on_delete(sender, instance, **kwargs):
    """Release allocation-detail BOE provenance when a debit row is deleted."""
    from apps.license.services.allocation_boe_utilisation import clear_boe_utilisation

    clear_boe_utilisation(instance.pk)


def _recalculate_boe_exchange_rate(boe_id: int, force: bool = False) -> None:
    """Recalculate and persist the exchange rate on a BOE from its row totals.

    Uses .update() (not .save()) to avoid re-triggering BillOfEntryModel.save()
    and the associated signals — preventing any infinite-loop risk.

    When force=True (ledger upload), always writes the computed rate regardless of
    the current stored value. When force=False (signal-triggered), only updates
    when the new rate differs by more than 1 to prevent spurious writes.
    """
    try:
        boe = BillOfEntryModel.objects.get(pk=boe_id)
        total_fc = boe.get_total_fc
        total_inr = boe.get_total_inr
        if total_fc > DEC_0:
            new_ex = (total_inr / total_fc).quantize(DEC_EX_0)
        else:
            return  # No FC totals — nothing to update
        if force:
            BillOfEntryModel.objects.filter(pk=boe_id).update(exchange_rate=new_ex)
        else:
            current = _to_decimal(boe.exchange_rate, DEC_EX_0)
            if abs(new_ex - current) > Decimal("1"):
                BillOfEntryModel.objects.filter(pk=boe_id).update(exchange_rate=new_ex)
    except (BillOfEntryModel.DoesNotExist, DivisionByZero, ZeroDivisionError, InvalidOperation, TypeError):
        pass


@receiver(post_save, sender=RowDetails, dispatch_uid="recalc_exchange_rate_on_save")
def recalc_exchange_rate_on_row_save(sender, instance, **kwargs):
    """Recalculate BOE exchange rate after a RowDetails row is saved."""
    if not instance.bill_of_entry_id:
        return

    boe_id = instance.bill_of_entry_id

    def _job():
        _recalculate_boe_exchange_rate(boe_id)

    try:
        transaction.on_commit(_job)
    except Exception:
        _job()


@receiver(post_delete, sender=RowDetails, dispatch_uid="recalc_exchange_rate_on_delete")
def recalc_exchange_rate_on_row_delete(sender, instance, **kwargs):
    """Recalculate BOE exchange rate after a RowDetails row is deleted."""
    if not instance.bill_of_entry_id:
        return

    boe_id = instance.bill_of_entry_id

    def _job():
        _recalculate_boe_exchange_rate(boe_id)

    try:
        transaction.on_commit(_job)
    except Exception:
        _job()
