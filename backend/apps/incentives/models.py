from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import Q


class ScripLedgerEntry(models.Model):
    """Append-only ledger row for an incentive scrip (RODTEP/ROSTL/MEIS/SEIS).

    `amount` is signed: credits (+) ISSUE / TRANSFER_IN / ADJUSTMENT, debits (-) UTILISATION / TRANSFER_OUT /
    CANCELLATION. Balance is always recomputed by summing, never stored.
    """

    ISSUE, TRANSFER_IN, UTILISATION, TRANSFER_OUT, CANCELLATION, ADJUSTMENT = (
        "ISSUE", "TRANSFER_IN", "UTILISATION", "TRANSFER_OUT", "CANCELLATION", "ADJUSTMENT")
    CREDIT_TYPES = (ISSUE, TRANSFER_IN)
    DEBIT_TYPES = (UTILISATION, TRANSFER_OUT, CANCELLATION)
    ENTRY_TYPES = [(t, t) for t in (ISSUE, TRANSFER_IN, UTILISATION, TRANSFER_OUT, CANCELLATION, ADJUSTMENT)]

    scrip = models.ForeignKey("license.IncentiveLicense", on_delete=models.PROTECT, related_name="ledger_entries")
    entry_type = models.CharField(max_length=15, choices=ENTRY_TYPES)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    effective_date = models.DateField()
    idempotency_key = models.CharField(max_length=100, unique=True)
    reference = models.CharField(max_length=100, blank=True, default="")
    reverses = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversal")
    note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["scrip", "effective_date"])]
        constraints = [
            models.CheckConstraint(condition=~Q(amount=Decimal("0")), name="scripledger_amount_nonzero"),
            models.CheckConstraint(
                condition=(Q(entry_type__in=["ISSUE", "TRANSFER_IN"], amount__gt=0)
                       | Q(entry_type__in=["UTILISATION", "TRANSFER_OUT", "CANCELLATION"], amount__lt=0)
                       | Q(entry_type="ADJUSTMENT")),
                name="scripledger_sign_matches_type"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionDenied("Ledger entries are immutable; post a reversal instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Ledger entries are immutable.")
