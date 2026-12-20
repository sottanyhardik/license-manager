from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Sum

from .models import ScripLedgerEntry as E


def balance(scrip_id, as_of=None) -> Decimal:
    qs = E.objects.filter(scrip_id=scrip_id)
    if as_of:
        qs = qs.filter(effective_date__lte=as_of)
    return qs.aggregate(t=Sum("amount"))["t"] or Decimal("0")


def post(scrip, entry_type, amount, effective_date, idempotency_key, *, reference="", note="", user=None, reverses=None, enforce=True):
    """Post one entry. Retrying the same key returns the original; debits can't overdraw the scrip."""
    amount = Decimal(amount)
    if entry_type in E.DEBIT_TYPES:
        amount = -abs(amount)
    elif entry_type in E.CREDIT_TYPES:
        amount = abs(amount)
    with transaction.atomic():
        # row lock serialises concurrent postings per scrip
        type(scrip).objects.select_for_update().get(pk=scrip.pk)
        existing = E.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing
        if enforce and amount < 0 and balance(scrip.pk) + amount < 0:
            raise ValueError("Insufficient scrip balance")
        try:
            return E.objects.create(
                scrip=scrip, entry_type=entry_type, amount=amount, effective_date=effective_date,
                idempotency_key=idempotency_key, reference=reference, note=note, created_by=user, reverses=reverses)
        except IntegrityError as exc:
            raise ValueError(f"Invalid ledger entry: {exc}") from exc


def reverse(entry, idempotency_key, effective_date, *, user=None, note=""):
    """Correct a posted entry by posting its opposite (authorisation is the caller's job)."""
    return post(entry.scrip, E.ADJUSTMENT, -entry.amount, effective_date, idempotency_key,
                reference=f"reversal of #{entry.pk}", note=note, user=user, reverses=entry)


def sync_from_license(scrip):
    """Mirror IncentiveLicense value and SALE trade lines into the ledger (append-only deltas).

    Source of truth for now stays license_value / trade lines; the ledger records every change so
    balance(scrip) must equal scrip.balance_value (see drift()).
    """
    desired = {"issue": (E.ISSUE, scrip.license_value)}
    for tl in scrip.trade_lines.filter(trade__direction="SALE"):
        desired[f"tl:{tl.pk}"] = (E.TRANSFER_OUT, -tl.license_value)
    today = scrip.license_date
    with transaction.atomic():
        type(scrip).objects.select_for_update().get(pk=scrip.pk)
        posted = {r["reference"]: (r["t"], r["n"]) for r in E.objects.filter(scrip=scrip)
                  .values("reference").annotate(t=Sum("amount"), n=Count("id"))}
        # lines removed from the trade are neutralised too
        for ref in set(posted) - set(desired):
            if ref == "issue" or ref.startswith("tl:"):
                desired[ref] = (E.ADJUSTMENT, Decimal("0"))
        for ref, (etype, want) in desired.items():
            have, n = posted.get(ref, (Decimal("0"), 0))
            delta = want - have
            if delta == 0:
                continue
            post(scrip, etype if n == 0 and (delta > 0) == (etype in E.CREDIT_TYPES) else E.ADJUSTMENT,
                 delta, today, f"sync:{scrip.pk}:{ref}:{n}", reference=ref, enforce=False)


def drift(scrip) -> Decimal:
    """Ledger balance minus stored balance_value; non-zero means the two disagree."""
    return balance(scrip.pk) - scrip.balance_value
