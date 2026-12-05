# reconciliation/selectors.py
"""
Detection queries for the BOE / Invoice Reconciliation panel (Phase 1).

Business rule: One physical import may generate multiple documents, but it
must produce exactly one licence debit.

Every function here is READ-ONLY (never writes to the DB) and returns a
plain list of dicts (or a single summary dict) built from the existing
`trade` / `bill_of_entry` / `license` models — there is no new
source-of-truth data here, only detection of where the rule above is
currently violated or unlinked.

NOTE (Hidden BOEs / previous-owner utilisation, see
`apps.bill_of_entry.models.OTH_INVOICE_MARKER`): `missing_invoice()`
below already naturally excludes a hidden BOE (`invoice_no == "OTH"` is
neither null nor `""`) — the Pending BOE rule (a previous-owner BOE must
never surface as needing an invoice / an invoice-matching candidate).
The pure document/data-integrity checks (`duplicate_debits`,
`duplicate_boes`, `cif_comparison`, `qty_comparison`, `multi_boe_per_
invoice`, `multi_invoice_per_boe`) deliberately still do NOT exclude
hidden BOEs — a hidden BOE is still a real, physical document that was
genuinely filed, and these checks ask "is the document trail internally
consistent," not "should this be tradeable/matchable," so they keep
seeing hidden BOEs exactly as before. Do NOT "fix" that in a future PR.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

from django.conf import settings
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT, DEC_0, DEC_000
from apps.trade.models import LicenseTrade, LicenseTradeLine
from apps.license.services.planning_entitlement import PlanningEntitlementService
from apps.license.models import LicenseImportItemsModel

# Every direction the trade form treats as "BOE-eligible" — i.e. everything
# except PURCHASE (see frontend/src/pages/TradeForm.tsx's
# `formData.direction !== 'PURCHASE'` condition). This matches the set used
# by `LicenseImportItemSerializer.get_billed_no_boe` and the trade form's
# BOE-attachment UI; it is intentionally broader than the balance
# calculator's `direction='SALE'`-only filter (calculate_trade), which is
# concerned only with what actually debits a licence.
NON_PURCHASE_DIRECTIONS = ~Q(direction=LicenseTrade.DIR_PURCHASE)
# Same condition, expressed relative to a `LicenseTradeLine` queryset
# (traversing the `trade` FK) rather than a `LicenseTrade` queryset directly.
NON_PURCHASE_TRADE_LINE_DIRECTIONS = ~Q(trade__direction=LicenseTrade.DIR_PURCHASE)

# Directions where "us" is on the `to_company` side of the trade (we are the
# buyer) — see TradeForm.tsx's `isPurchaseType` ternary for
# `handlePrefillInvoiceNumber`. For these, the external counterparty is
# `from_company`; for every other direction (SALE / COMMISSION_SALE), "us"
# is `from_company` and the counterparty is `to_company`.
_BUYER_SIDE_DIRECTIONS = {LicenseTrade.DIR_PURCHASE, LicenseTrade.DIR_COMMISSION_PURCHASE}


QTY_PLACES = Decimal("0.001")
CIF_PLACES = Decimal("0.01")


def _qty(value) -> Decimal:
    if value is None:
        value = DEC_000
    return Decimal(str(value)).quantize(QTY_PLACES, rounding=ROUND_HALF_UP)


def _cif(value) -> Decimal:
    if value is None:
        value = DEC_0
    return Decimal(str(value)).quantize(CIF_PLACES, rounding=ROUND_HALF_UP)


def _counterparty_name(trade: LicenseTrade) -> str | None:
    """External counterparty company name for a trade, direction-aware."""
    company = trade.from_company if trade.direction in _BUYER_SIDE_DIRECTIONS else trade.to_company
    return company.name if company else None


def _sr_number_label(item) -> str | None:
    return str(item) if item is not None else None


def _license_number(item) -> str | None:
    if item is not None and item.license_id:
        return item.license.license_number
    return None


# ---------------------------------------------------------------------------
# 1. Missing BOE
# ---------------------------------------------------------------------------

def missing_boe() -> list[dict]:
    """
    Row-level version of `get_billed_no_boe`
    (`apps.license.serializers.license`:238-264): one row per
    `LicenseTradeLine` on a BOE-eligible trade (`NON_PURCHASE_DIRECTIONS`)
    whose parent trade has no BOE linked at all (`trade.boes` empty).
    """
    lines = (
        LicenseTradeLine.objects
        .filter(NON_PURCHASE_TRADE_LINE_DIRECTIONS, trade__boes__isnull=True)
        .select_related(
            "trade", "trade__from_company", "trade__to_company",
            "sr_number", "sr_number__license",
        )
        .order_by("-trade__invoice_date", "-trade_id")
    )
    return [
        {
            "trade_line_id": line.id,
            "trade_id": line.trade_id,
            "invoice_number": line.trade.invoice_number,
            "invoice_date": line.trade.invoice_date,
            "counterparty": _counterparty_name(line.trade),
            "cif_fc": line.cif_fc,
            "qty_kg": line.qty_kg,
            "license_number": _license_number(line.sr_number),
            "sr_number_label": _sr_number_label(line.sr_number),
        }
        for line in lines
    ]


# ---------------------------------------------------------------------------
# 2. Missing Invoice
# ---------------------------------------------------------------------------

def missing_invoice() -> list[dict]:
    """
    BOEs with no invoice number stamped — "has this BOE ever been invoiced
    at all," a data-quality/reconciliation question. NO LONGER the same
    predicate `bill_of_entry/views/boe.py`'s `available_for_trade=true`
    uses: that picker now allows selecting an already-invoiced BOE for a
    SECOND trade too (a single physical BOE can legitimately be linked to
    many invoices — see that view's docstring), so it only excludes
    OTH-marked BOEs. This report's "never invoiced" question is orthogonal
    and intentionally unchanged.

    Excludes BOEs that have been explicitly resolved via the Licence Balance
    Workspace's "mark as external invoice" action (an active
    `ExternalInvoiceLink` on any of the BOE's debit rows) — those have a
    real, user-confirmed invoice reference even though it isn't a system
    `LicenseTradeLine`, so they shouldn't keep showing up as unresolved.

    Also naturally excludes hidden (previous-owner) BOEs — `invoice_no ==
    OTH_INVOICE_MARKER` is neither null nor `""`, so the filter below
    already treats a hidden BOE as "has an invoice", satisfying the
    Pending BOE rule without a separate exclusion.
    """
    from apps.reconciliation.models import ExternalInvoiceLink

    boes = (
        BillOfEntryModel.objects
        .filter(Q(invoice_no__isnull=True) | Q(invoice_no=""))
        .exclude(
            item_details__external_invoice_links__status=ExternalInvoiceLink.STATUS_ACTIVE,
            item_details__external_invoice_links__is_current=True,
        )
        .select_related("company", "port")
        .prefetch_related(
            "item_details", "item_details__sr_number", "item_details__sr_number__license",
        )
        .order_by("-bill_of_entry_date")
    )
    return [
        {
            "boe_id": boe.id,
            "bill_of_entry_number": boe.bill_of_entry_number,
            "bill_of_entry_date": boe.bill_of_entry_date,
            "total_cif_fc": boe.get_total_fc,
            "total_quantity": boe.get_total_quantity,
            "license_numbers": boe.get_licenses,
        }
        for boe in boes
    ]


# ---------------------------------------------------------------------------
# 3. Duplicate Debits (the literal double-debit bug scenario)
# ---------------------------------------------------------------------------

def duplicate_debits() -> list[dict]:
    """
    The double-debit scenario the calculator deliberately leaves
    unresolved absent an explicit allocation (see
    `LicenseBalanceCalculator.calculate_debit`'s docstring): a SALE
    `LicenseTradeLine` debits a `sr_number`, AND a `RowDetails` DEBIT row
    debits the SAME `sr_number`, with no `InvoiceBOEAllocation` tying the
    two together. Both amounts are still counted today — this is a DATA
    problem for an operator to resolve (create an allocation via the
    reconciliation workbench, or ignore), not something the calculator
    should silently guess at.

    Phase A update: `calculate_debit()`'s exclusion is now ALLOCATION-
    DRIVEN, not BOE-linkage-driven -- merely having this BOE in the
    trade's `boes` M2M no longer excludes anything on its own. So "already
    excluded" here means "an ACTIVE, current `InvoiceBOEAllocation` row
    exists for this EXACT (trade_line, row_details) pair" -- matching
    `calculate_debit()`'s real exclusion condition -- rather than the
    former "row.bill_of_entry_id is in trade.boes" check, which tested a
    BOE-level linkage the calculator no longer reads.

    Batched as three queries (SALE lines, their sr_numbers' debit rows,
    and the allocated (trade_line, row_details) pairs) plus an in-memory
    join, rather than a query per trade line, to avoid N+1s over what
    could be a large `RowDetails` table.
    """
    from apps.reconciliation.models import InvoiceBOEAllocation

    sale_lines = list(
        LicenseTradeLine.objects
        .filter(trade__direction=LicenseTrade.DIR_SALE)
        .select_related("trade", "sr_number", "sr_number__license")
    )
    if not sale_lines:
        return []

    sr_ids = {line.sr_number_id for line in sale_lines}
    debit_rows_by_sr: dict[int, list[RowDetails]] = defaultdict(list)
    for row in (
        RowDetails.objects
        .filter(sr_number_id__in=sr_ids, transaction_type=DEBIT)
        .select_related("bill_of_entry")
    ):
        debit_rows_by_sr[row.sr_number_id].append(row)

    trade_line_ids = [line.id for line in sale_lines]
    allocated_pairs: set[tuple[int, int]] = set(
        InvoiceBOEAllocation.objects
        .filter(
            trade_line_id__in=trade_line_ids,
            status=InvoiceBOEAllocation.STATUS_ACTIVE,
            is_current=True,
        )
        .values_list("trade_line_id", "row_details_id")
    )

    results: list[dict] = []
    for line in sale_lines:
        for row in debit_rows_by_sr.get(line.sr_number_id, []):
            if row.bill_of_entry_id is None:
                # No BOE to reconcile against at all -- not a duplicate-
                # debit candidate (unrelated data anomaly, same as before).
                continue
            if (line.id, row.id) in allocated_pairs:
                # Already excluded by calculate_debit()'s allocation-driven
                # exclusion (an ACTIVE InvoiceBOEAllocation exists for this
                # exact trade_line/row_details pair) — not a duplicate in
                # practice.
                continue
            invoice_debit = line.cif_fc or DEC_0
            boe_debit = row.cif_fc or DEC_0
            results.append({
                "sr_number_id": line.sr_number_id,
                "sr_number_label": _sr_number_label(line.sr_number),
                "license_number": _license_number(line.sr_number),
                "trade_id": line.trade_id,
                "invoice_number": line.trade.invoice_number,
                "boe_id": row.bill_of_entry_id,
                "bill_of_entry_number": row.bill_of_entry.bill_of_entry_number if row.bill_of_entry else None,
                "invoice_debit": invoice_debit,
                "boe_debit": boe_debit,
                "difference": abs(invoice_debit - boe_debit),
            })
    return results



# ---------------------------------------------------------------------------
# 3b. Missing direct-sale source coverage
# ---------------------------------------------------------------------------

def missing_direct_sale_source() -> list[dict]:
    """Import items whose stored availability implies direct-sale coverage but no source rows prove it."""
    service = PlanningEntitlementService()
    rows = (
        LicenseImportItemsModel.objects
        .select_related("license", "hs_code")
        .prefetch_related("items")
        .order_by("license__license_number", "serial_number", "id")
    )
    results: list[dict] = []
    for item in rows:
        entitlement = service.for_import_item(item)
        if entitlement.direct_sale_source_status != "INCOMPLETE":
            continue
        results.append({
            "exception_type": "MISSING_DIRECT_SALE_SOURCE",
            "import_item_id": item.id,
            "license_id": item.license_id,
            "license_number": entitlement.license_number,
            "sr_number_label": _sr_number_label(item),
            "canonical_item_id": entitlement.canonical_item_id,
            "canonical_item_name": entitlement.canonical_item_name,
            "hsn": entitlement.hsn,
            "description": entitlement.original_description,
            "stored_available_quantity": item.available_quantity or DEC_0,
            "canonical_available_quantity": entitlement.available_quantity,
            "stored_available_cif": item.available_value or DEC_0,
            "canonical_available_cif": entitlement.available_cif,
            "direct_sale_quantity": entitlement.direct_sale_quantity,
            "direct_sale_cif": entitlement.direct_sale_cif,
            "direct_sale_source_status": entitlement.direct_sale_source_status,
            "reason": "Stored availability differs from canonical recalculation but no traceable direct-sale source rows exist.",
            "recommended_action": "Link or import the authoritative direct-sale source, or reconcile the stale stored balance.",
            "warnings": list(entitlement.warnings),
            "source_transaction_refs": entitlement.source_transaction_refs,
        })
    return results


# ---------------------------------------------------------------------------
# 3c. Stale cached import-item availability
# ---------------------------------------------------------------------------

def _planned_not_committed_totals(item: LicenseImportItemsModel) -> tuple[Decimal, Decimal]:
    from apps.license.models import LicenseItemPlan

    totals = LicenseItemPlan.objects.filter(
        import_item=item,
        is_active=True,
        is_deleted=False,
    ).aggregate(
        quantity=Coalesce(Sum("remaining_quantity"), Sum("planned_quantity"), Value(DEC_000), output_field=DecimalField()),
        cif=Coalesce(Sum("remaining_cif_fc"), Sum("planned_cif_fc"), Value(DEC_0), output_field=DecimalField()),
    )
    return _qty(totals["quantity"]), _cif(totals["cif"])


def cached_balance_reconciliation_snapshot(item: LicenseImportItemsModel) -> dict:
    """Stored cache versus canonical SYS-OD-001 balance for one import item."""
    entitlement = PlanningEntitlementService().for_import_item(item)
    stored_available_quantity = _qty(item.available_quantity)
    stored_available_cif = _cif(item.available_value)
    planned_quantity, planned_cif = _planned_not_committed_totals(item)
    discrepancies: dict[str, dict[str, Decimal]] = {}
    if stored_available_quantity != entitlement.available_quantity:
        discrepancies["stored_available_quantity"] = {
            "stored": stored_available_quantity,
            "canonical": entitlement.available_quantity,
            "difference": entitlement.available_quantity - stored_available_quantity,
        }
    if stored_available_cif != entitlement.available_cif:
        discrepancies["stored_available_cif"] = {
            "stored": stored_available_cif,
            "canonical": entitlement.available_cif,
            "difference": entitlement.available_cif - stored_available_cif,
        }
    warnings = list(entitlement.warnings)
    if entitlement.direct_sale_source_status == "INCOMPLETE":
        warnings.append("No direct-sale source rows prove whether the stale cache is direct-sale consumption or a cache error.")
    return {
        "exception_type": "STALE_CACHED_BALANCE",
        "import_item_id": item.id,
        "license_id": item.license_id,
        "license_number": entitlement.license_number,
        "sr_number_label": _sr_number_label(item),
        "canonical_item_id": entitlement.canonical_item_id,
        "canonical_item_name": entitlement.canonical_item_name,
        "hsn": entitlement.hsn,
        "original_quantity": entitlement.total_quantity,
        "original_cif": entitlement.total_cif,
        "stored_available_quantity": stored_available_quantity,
        "canonical_available_quantity": entitlement.available_quantity,
        "stored_available_cif": stored_available_cif,
        "canonical_available_cif": entitlement.available_cif,
        "verified_debited_quantity": entitlement.debited_quantity,
        "verified_debited_cif": entitlement.debited_cif,
        "outstanding_allotted_quantity": entitlement.outstanding_allotted_quantity,
        "outstanding_allotted_cif": entitlement.outstanding_allotted_cif,
        "verified_direct_sale_quantity": entitlement.direct_sale_quantity,
        "verified_direct_sale_cif": entitlement.direct_sale_cif,
        "direct_sale_source_status": entitlement.direct_sale_source_status,
        "source_completeness": entitlement.direct_sale_source_status,
        "planned_not_committed_quantity": planned_quantity,
        "planned_not_committed_cif": planned_cif,
        "unlinked_or_unresolved_quantity": DEC_000 if entitlement.direct_sale_source_status != "INCOMPLETE" else abs(entitlement.available_quantity - stored_available_quantity),
        "unlinked_or_unresolved_cif": DEC_0 if entitlement.direct_sale_source_status != "INCOMPLETE" else abs(entitlement.available_cif - stored_available_cif),
        "discrepancies": discrepancies,
        "warnings": warnings,
        "source_transaction_refs": entitlement.source_transaction_refs,
        "formula": "max(0, qty - debited_qty - outstanding_allotted_qty - direct_sale_qty)",
        "recommended_action": "Run dry-run reconciliation, verify source completeness, then apply audited recalculation if the canonical snapshot is accepted.",
    }


def stale_cached_balances() -> list[dict]:
    rows = (
        LicenseImportItemsModel.objects
        .select_related("license", "hs_code")
        .prefetch_related("items")
        .order_by("license__license_number", "serial_number", "id")
    )
    results = []
    for item in rows:
        snapshot = cached_balance_reconciliation_snapshot(item)
        if snapshot["discrepancies"]:
            results.append(snapshot)
    return results


# ---------------------------------------------------------------------------
# 3c. Duplicate source identity exceptions
# ---------------------------------------------------------------------------

def _duplicate_group_row(*, duplicate_type: str, source_reference: str, source_ids: list[int], canonical_source_id: int, evidence: dict, reason: str, recommended_action: str) -> dict:
    return {
        "exception_type": "DUPLICATE_SOURCE",
        "duplicate_type": duplicate_type,
        "source_reference": source_reference,
        "source_ids": source_ids,
        "canonical_source_id": canonical_source_id,
        "evidence": evidence,
        "reason": reason,
        "recommended_action": recommended_action,
        "status": "REVIEW_REQUIRED",
    }


def duplicate_sources() -> list[dict]:
    """Duplicate authoritative source identities that could double-consume.

    This is stricter than amount/date similarity: rows are grouped only by
    explicit source identifiers or exact formal allocation identity. It is
    read-only and selects the earliest row id as the canonical candidate for
    operator review without deleting or mutating historical rows.
    """
    from apps.reconciliation.models import InvoiceBOEAllocation

    results: list[dict] = []

    source_ref_rows = (
        LicenseTrade.objects
        .filter(source_document_number__gt="")
        .values("direction", "source_document_number", "from_company_id", "to_company_id")
        .annotate(row_count=Count("id"))
        .filter(row_count__gt=1)
        .order_by("source_document_number", "direction")
    )
    for group in source_ref_rows:
        trades = list(
            LicenseTrade.objects
            .filter(
                direction=group["direction"],
                source_document_number=group["source_document_number"],
                from_company_id=group["from_company_id"],
                to_company_id=group["to_company_id"],
            )
            .order_by("id")
            .values("id", "invoice_number", "invoice_date", "from_company_id", "to_company_id")
        )
        source_ids = [row["id"] for row in trades]
        results.append(_duplicate_group_row(
            duplicate_type="DUPLICATE_TRADE_SOURCE_REFERENCE",
            source_reference=f'{group["direction"]}:{group["source_document_number"]}:from:{group["from_company_id"]}:to:{group["to_company_id"]}',
            source_ids=source_ids,
            canonical_source_id=source_ids[0],
            evidence={
                "source_document_number": group["source_document_number"],
                "direction": group["direction"],
                "from_company_id": group["from_company_id"],
                "to_company_id": group["to_company_id"],
                "trades": trades,
            },
            reason="Multiple trade records carry the same authoritative source document reference.",
            recommended_action="Review the duplicate trade source group and keep one canonical consumption record; reverse or correct duplicates through audited actions.",
        ))

    source_line_groups = (
        LicenseTradeLine.objects
        .filter(transaction_pair_uuid__isnull=False, trade__direction=LicenseTrade.DIR_SALE)
        .values("transaction_pair_uuid", "sr_number_id")
        .annotate(row_count=Count("id"))
        .filter(row_count__gt=1)
        .order_by("transaction_pair_uuid", "sr_number_id")
    )
    for group in source_line_groups:
        lines = list(
            LicenseTradeLine.objects
            .filter(
                transaction_pair_uuid=group["transaction_pair_uuid"],
                sr_number_id=group["sr_number_id"],
                trade__direction=LicenseTrade.DIR_SALE,
            )
            .select_related("trade")
            .order_by("id")
            .values("id", "trade_id", "trade__invoice_number", "sr_number_id", "qty_kg", "cif_fc")
        )
        source_ids = [row["id"] for row in lines]
        results.append(_duplicate_group_row(
            duplicate_type="DUPLICATE_TRADE_SOURCE_LINE",
            source_reference=f'transaction_pair_uuid:{group["transaction_pair_uuid"]}:sr_number:{group["sr_number_id"]}',
            source_ids=source_ids,
            canonical_source_id=source_ids[0],
            evidence={
                "transaction_pair_uuid": str(group["transaction_pair_uuid"]),
                "sr_number_id": group["sr_number_id"],
                "lines": lines,
            },
            reason="Multiple sale lines carry the same authoritative source-line identity for the same licence item.",
            recommended_action="Review the duplicate sale source-line group and reverse or correct duplicate consumption through audited actions.",
        ))

    allocation_groups = (
        InvoiceBOEAllocation.objects
        .filter(status=InvoiceBOEAllocation.STATUS_ACTIVE, is_current=True)
        .values("trade_line_id", "row_details_id")
        .annotate(row_count=Count("id"))
        .filter(row_count__gt=1)
        .order_by("trade_line_id", "row_details_id")
    )
    for group in allocation_groups:
        allocations = list(
            InvoiceBOEAllocation.objects
            .filter(
                status=InvoiceBOEAllocation.STATUS_ACTIVE,
                is_current=True,
                trade_line_id=group["trade_line_id"],
                row_details_id=group["row_details_id"],
            )
            .order_by("id")
            .values("id", "allocated_qty", "allocated_cif_fc", "allocated_cif_inr")
        )
        source_ids = [row["id"] for row in allocations]
        results.append(_duplicate_group_row(
            duplicate_type="DUPLICATE_FORMAL_INVOICE_BOE_ALLOCATION",
            source_reference=f'trade_line:{group["trade_line_id"]}:row_details:{group["row_details_id"]}',
            source_ids=source_ids,
            canonical_source_id=source_ids[0],
            evidence={
                "trade_line_id": group["trade_line_id"],
                "row_details_id": group["row_details_id"],
                "allocations": allocations,
            },
            reason="More than one active current formal invoice/BOE allocation exists for the same source line pair.",
            recommended_action="Review the allocation ledger and reverse duplicate current rows without deleting historical evidence.",
        ))

    return results


# ---------------------------------------------------------------------------
# 4. Duplicate BOEs (literal duplicate documents)
# ---------------------------------------------------------------------------

def duplicate_boes() -> list[dict]:
    """
    Literal duplicate BOE *records* (the same physical document entered
    twice) — a separate concern from `duplicate_debits()` above, which
    feeds the "Merge" action (reuses the existing `merge_boe` service, see
    `apps.bill_of_entry.services.boe_service.merge_boe`).

    Exact `(bill_of_entry_number, bill_of_entry_date)` collisions are
    already prevented by `BillOfEntryModel.Meta.unique_together`, so this
    detects NEAR-duplicates instead: same company + port + date, a
    DIFFERENT bill_of_entry_number, and near-identical total CIF (within
    `settings.RECONCILIATION_CIF_TOLERANCE`).
    """
    tolerance: Decimal = settings.RECONCILIATION_CIF_TOLERANCE

    rows = BillOfEntryModel.objects.filter(
        company__isnull=False, port__isnull=False, bill_of_entry_date__isnull=False,
    ).values("id", "company_id", "port_id", "bill_of_entry_date", "bill_of_entry_number")

    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["company_id"], row["port_id"], row["bill_of_entry_date"])].append(row)

    candidate_pairs = []
    candidate_ids: set[int] = set()
    for group in groups.values():
        if len(group) < 2:
            continue
        for a, b in combinations(group, 2):
            if a["bill_of_entry_number"] == b["bill_of_entry_number"]:
                continue  # would already be blocked by the DB unique constraint
            candidate_pairs.append((a, b))
            candidate_ids.add(a["id"])
            candidate_ids.add(b["id"])

    if not candidate_pairs:
        return []

    totals = {
        boe.id: boe.get_total_fc
        for boe in BillOfEntryModel.objects.filter(id__in=candidate_ids)
    }

    results = []
    for a, b in candidate_pairs:
        diff = abs(totals[a["id"]] - totals[b["id"]])
        if diff <= tolerance:
            results.append({
                "boe_id_a": a["id"],
                "bill_of_entry_number_a": a["bill_of_entry_number"],
                "boe_id_b": b["id"],
                "bill_of_entry_number_b": b["bill_of_entry_number"],
                "reason": (
                    f"Same company/port/date, CIF difference {diff} "
                    f"within tolerance ({tolerance})"
                ),
            })
    return results


# ---------------------------------------------------------------------------
# 5/6. CIF / Quantity comparison
# ---------------------------------------------------------------------------

def _linked_trade_comparison(*, trade_field: str, boe_field: str, tolerance: Decimal) -> list[dict]:
    """
    Shared implementation for `cif_comparison()` / `qty_comparison()`: for
    every trade with `boes` linked, compare
    `Sum(LicenseTradeLine.<trade_field>)` against
    `Sum(RowDetails.<boe_field>)` (DEBIT rows only, on the linked BOEs),
    flagging where the absolute difference exceeds `tolerance`.

    Three queries total regardless of table size: trades (+ prefetch
    `boes`), a grouped sum of trade-line amounts, and a grouped sum of BOE
    debit-row amounts — never one query per trade.
    """
    trades = list(
        LicenseTrade.objects
        .filter(boes__isnull=False)
        .distinct()
        .prefetch_related("boes")
    )
    if not trades:
        return []

    trade_ids = [t.id for t in trades]
    invoice_totals = {
        row["trade_id"]: row["total"]
        for row in (
            LicenseTradeLine.objects
            .filter(trade_id__in=trade_ids)
            .values("trade_id")
            .annotate(total=Coalesce(Sum(trade_field), Value(DEC_0), output_field=DecimalField()))
        )
    }

    boe_ids = {boe.id for trade in trades for boe in trade.boes.all()}
    boe_totals = {
        row["bill_of_entry_id"]: row["total"]
        for row in (
            RowDetails.objects
            .filter(bill_of_entry_id__in=boe_ids, transaction_type=DEBIT)
            .values("bill_of_entry_id")
            .annotate(total=Coalesce(Sum(boe_field), Value(DEC_0), output_field=DecimalField()))
        )
    }

    results = []
    for trade in trades:
        boes = list(trade.boes.all())
        boe_side_total = sum((boe_totals.get(boe.id, DEC_0) for boe in boes), DEC_0)
        invoice_side_total = invoice_totals.get(trade.id, DEC_0)
        difference = invoice_side_total - boe_side_total
        if abs(difference) > tolerance:
            results.append({
                "trade_id": trade.id,
                "invoice_number": trade.invoice_number,
                "boe_numbers": [boe.bill_of_entry_number for boe in boes],
                "invoice_total": invoice_side_total,
                "boe_total": boe_side_total,
                "difference": difference,
            })
    return results


def cif_comparison() -> list[dict]:
    """Invoice CIF vs linked-BOE debit CIF, flagged beyond `RECONCILIATION_CIF_TOLERANCE`."""
    return _linked_trade_comparison(
        trade_field="cif_fc", boe_field="cif_fc",
        tolerance=settings.RECONCILIATION_CIF_TOLERANCE,
    )


def _quantity_evidence(invoice_qty: Decimal, boe_qty: Decimal) -> dict:
    valid_invoice = invoice_qty > DEC_0
    valid_boe = boe_qty > DEC_0
    if valid_invoice and valid_boe:
        consumption_qty = max(invoice_qty, boe_qty)
        quantity_source = "INVOICE_GREATER_THAN_BOE" if invoice_qty >= boe_qty else "BOE_GREATER_THAN_INVOICE"
    elif valid_invoice:
        consumption_qty = invoice_qty
        quantity_source = "INVOICE_ONLY"
    elif valid_boe:
        consumption_qty = boe_qty
        quantity_source = "BOE_FALLBACK"
    else:
        consumption_qty = DEC_0
        quantity_source = "NO_VALID_QUANTITY"
    return {
        "consumption_total": consumption_qty,
        "quantity_source": quantity_source,
        "quantity_mismatch": (valid_invoice and valid_boe and invoice_qty != boe_qty) or (not valid_invoice and valid_boe),
    }


def _formal_qty_comparison() -> list[dict]:
    from apps.reconciliation.models import InvoiceBOEAllocation

    allocations = (
        InvoiceBOEAllocation.objects
        .filter(status=InvoiceBOEAllocation.STATUS_ACTIVE, is_current=True)
        .select_related("trade_line__trade", "row_details__bill_of_entry")
        .order_by("trade_line__trade_id", "id")
    )
    rows = []
    for allocation in allocations:
        invoice_qty = allocation.trade_line.qty_kg or DEC_0
        boe_qty = allocation.row_details.qty or DEC_0
        difference = invoice_qty - boe_qty
        if abs(difference) <= settings.RECONCILIATION_QTY_TOLERANCE:
            continue
        trade = allocation.trade_line.trade
        boe = allocation.row_details.bill_of_entry
        rows.append({
            "trade_id": trade.id,
            "trade_line_id": allocation.trade_line_id,
            "allocation_id": allocation.id,
            "invoice_number": trade.invoice_number,
            "boe_numbers": [boe.bill_of_entry_number],
            "row_details_id": allocation.row_details_id,
            "invoice_total": invoice_qty,
            "boe_total": boe_qty,
            "difference": difference,
            **_quantity_evidence(invoice_qty, boe_qty),
        })
    return rows


def qty_comparison() -> list[dict]:
    """Invoice quantity vs linked-BOE debit quantity, flagged beyond `RECONCILIATION_QTY_TOLERANCE`."""
    legacy_rows = _linked_trade_comparison(
        trade_field="qty_kg", boe_field="qty",
        tolerance=settings.RECONCILIATION_QTY_TOLERANCE,
    )
    formal_rows = _formal_qty_comparison()
    return formal_rows + [
        {**row, **_quantity_evidence(row["invoice_total"], row["boe_total"])}
        for row in legacy_rows
    ]


# ---------------------------------------------------------------------------
# 6/7. Multi-BOE / multi-invoice
# ---------------------------------------------------------------------------

def multi_boe_per_invoice() -> list[dict]:
    """Trades linking more than one BOE (`trade.boes.count() > 1`)."""
    trades = (
        LicenseTrade.objects
        .annotate(boe_count=Count("boes", distinct=True))
        .filter(boe_count__gt=1)
        .prefetch_related("boes")
    )
    return [
        {
            "trade_id": trade.id,
            "invoice_number": trade.invoice_number,
            "boe_numbers": [boe.bill_of_entry_number for boe in trade.boes.all()],
        }
        for trade in trades
    ]


def multi_invoice_per_boe() -> list[dict]:
    """BOEs linked from more than one trade (`boe.license_trades.count() > 1`)."""
    boes = (
        BillOfEntryModel.objects
        .annotate(trade_count=Count("license_trades", distinct=True))
        .filter(trade_count__gt=1)
        .prefetch_related("license_trades")
    )
    return [
        {
            "boe_id": boe.id,
            "bill_of_entry_number": boe.bill_of_entry_number,
            "invoice_numbers": [trade.invoice_number for trade in boe.license_trades.all()],
        }
        for boe in boes
    ]


# ---------------------------------------------------------------------------
# 8. Dashboard summary
# ---------------------------------------------------------------------------

def summary() -> dict:
    """Dashboard counter cards, aggregating the detection queries above."""
    total_boe = BillOfEntryModel.objects.count()
    total_import_invoices = (
        LicenseTrade.objects
        .filter(NON_PURCHASE_DIRECTIONS)
        .exclude(invoice_number="")
        .count()
    )

    cif_flags = cif_comparison()
    dup_debit_rows = duplicate_debits()
    flagged_trade_ids = (
        {row["trade_id"] for row in cif_flags} | {row["trade_id"] for row in dup_debit_rows}
    )

    matched = (
        LicenseTrade.objects
        .filter(NON_PURCHASE_DIRECTIONS, boes__isnull=False)
        .exclude(id__in=flagged_trade_ids)
        .distinct()
        .count()
    )

    missing_boe_rows = missing_boe()
    missing_direct_sale_source_rows = missing_direct_sale_source()
    duplicate_source_rows = duplicate_sources()
    stale_cached_balance_rows = stale_cached_balances()
    unmatched_invoice = len({row["trade_id"] for row in missing_boe_rows})
    unmatched_boe = len(missing_invoice())

    cif_difference = sum((row["difference"] for row in cif_flags), DEC_0)

    return {
        "total_boe": total_boe,
        "total_import_invoices": total_import_invoices,
        "matched": matched,
        "unmatched_boe": unmatched_boe,
        "unmatched_invoice": unmatched_invoice,
        "duplicate_debits": len(dup_debit_rows),
        "missing_direct_sale_source": len(missing_direct_sale_source_rows),
        "duplicate_sources": len(duplicate_source_rows),
        "stale_cached_balances": len(stale_cached_balance_rows),
        "cif_difference": cif_difference,
    }
