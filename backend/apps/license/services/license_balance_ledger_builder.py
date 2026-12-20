"""
LicenseBalanceLedgerBuilder — the single source of truth for one licence's
Financial Ledger, Customs Ledger relationships (Invoice<->BOE, BOE<->Allotment),
and reconciliation summary.

This module does ONLY calculation/query work and returns plain Python data
(dicts/Decimals/dates) — no ReportLab, no openpyxl, no DRF serialization, no
React/JSON-specific shaping. The three consumers format this data three
different ways:
  - `apps/license/services/exporters/license_balance_pdf.py` (PDF)
  - `apps/license/services/exporters/license_balance_excel.py` (Excel)
  - `apps/license/views/license_balance_ledger.py` (JSON API for the
    Licence Balance & Financial Reconciliation Workspace UI)

Every number here is read from the SAME annotated querysets
`LicenseBalanceCalculator` itself sums (`get_debit_rows`/`get_allotment_rows`/
`get_trade_rows`/`calculate_balance`) — this builder is a row-level breakdown
of that authoritative data, never an independent recomputation, so it cannot
silently drift from the Balance Engine.
"""
from __future__ import annotations

import re
from datetime import date as _date
from decimal import Decimal

DEC_0 = Decimal("0.00")
TOLERANCE = Decimal("10.00")


# ---------------------------------------------------------------------------
# Small shared formatting/lookup helpers (also used by the PDF exporter)
# ---------------------------------------------------------------------------

def split_invoice_numbers(raw):
    """Split a free-text invoice field into a clean, ordered, deduped list.

    Only splits on comma/semicolon/newline — NOT '/', because this system's
    own generated invoice numbers (`LicenseTrade.next_invoice_number`) are
    themselves in `PREFIX/FY/NNNN` form (e.g. "LGL/2026-27/0016"); splitting
    on '/' would shred a single invoice number into three fragments.
    """
    if not raw:
        return []
    seen = []
    for part in re.split(r'[,\n;]+', str(raw)):
        part = part.strip()
        if part and part not in seen:
            seen.append(part)
    return seen


def item_display_name(license_import_item, fallback=''):
    """Same "join item names, else description" convention used throughout
    the balance PDF/Excel exporters."""
    if license_import_item is None:
        return fallback or '-'
    if license_import_item.items.exists():
        return ', '.join(i.name for i in license_import_item.items.all())
    return license_import_item.description or fallback or '-'


def boe_invoice_allocation_map(license_obj):
    """
    {row_details_id: [invoice_number, ...]} of invoice numbers reconciled to
    each BOE debit row via active `InvoiceBOEAllocation` matches. One query
    for the whole license, to stay cheap on licenses with hundreds of BOEs.
    """
    from apps.reconciliation.models import InvoiceBOEAllocation

    alloc_map = {}
    rows = InvoiceBOEAllocation.objects.filter(
        row_details__sr_number__license=license_obj,
        status=InvoiceBOEAllocation.STATUS_ACTIVE,
        is_current=True,
    ).values_list('row_details_id', 'trade_line__trade__invoice_number')
    for row_details_id, invoice_number in rows:
        if invoice_number:
            alloc_map.setdefault(row_details_id, []).append(invoice_number)
    return alloc_map


def boe_external_invoice_map(license_obj):
    """{row_details_id: [invoice_number, ...]} of ACTIVE, current
    `ExternalInvoiceLink` invoice numbers per BOE debit row."""
    from apps.reconciliation.models import ExternalInvoiceLink

    ext_map = {}
    rows = ExternalInvoiceLink.objects.filter(
        row_details__sr_number__license=license_obj,
        status=ExternalInvoiceLink.STATUS_ACTIVE,
        is_current=True,
    ).values_list('row_details_id', 'invoice_number')
    for row_details_id, invoice_number in rows:
        ext_map.setdefault(row_details_id, []).append(invoice_number)
    return ext_map


def _dedupe(values):
    seen = []
    for v in values:
        if v and v not in seen:
            seen.append(v)
    return seen


def build_invoice_allocation_groups(license_obj):
    """
    One entry per SALE `LicenseTradeLine` with >=1 ACTIVE, current
    `InvoiceBOEAllocation` — every BOE allocated to that invoice combined
    into a single group, for the Financial Ledger's consolidated "BOE
    Allocation" row (see `LicenseBalanceLedgerBuilder.build_financial_ledger`).

    Uses each allocation's OWN `allocated_qty`/`allocated_cif_fc`/
    `allocated_cif_inr` — NOT the underlying BOE row's raw totals — so a
    BOE that is only PARTIALLY allocated to this invoice contributes only
    its allocated slice to the group; the unallocated remainder of that
    same BOE still shows up as its own ordinary "BOE" ledger row (see
    `build_financial_ledger`), never lost, never double-counted.
    """
    from apps.reconciliation.models import InvoiceBOEAllocation

    groups_by_trade_line = {}
    allocations = (
        InvoiceBOEAllocation.objects.filter(
            trade_line__sr_number__license=license_obj,
            status=InvoiceBOEAllocation.STATUS_ACTIVE,
            is_current=True,
        )
        .select_related(
            'trade_line__trade__to_company', 'trade_line__sr_number',
            'row_details__bill_of_entry__company', 'row_details__sr_number',
        )
        .prefetch_related('trade_line__sr_number__items', 'row_details__sr_number__items')
        .order_by('row_details__bill_of_entry__bill_of_entry_date', 'row_details__bill_of_entry__bill_of_entry_number')
    )
    for alloc in allocations:
        group = groups_by_trade_line.setdefault(alloc.trade_line_id, {
            'trade_line': alloc.trade_line,
            'allocations': [],
            'boe_numbers': [],
            'boe_dates': [],
            'companies': [],
            'item_names': [],
            'total_qty': DEC_0,
            'total_cif_fc': DEC_0,
            'total_cif_inr': DEC_0,
        })
        boe = alloc.row_details.bill_of_entry
        group['allocations'].append(alloc)
        group['boe_numbers'].append(boe.bill_of_entry_number if boe else '-')
        group['boe_dates'].append(boe.bill_of_entry_date if boe else None)
        if boe and boe.company:
            group['companies'].append(boe.company.name)
        group['item_names'].append(item_display_name(alloc.row_details.sr_number))
        group['total_qty'] += alloc.allocated_qty
        group['total_cif_fc'] += alloc.allocated_cif_fc
        group['total_cif_inr'] += alloc.allocated_cif_inr

    result = []
    for group in groups_by_trade_line.values():
        dated = [d for d in group['boe_dates'] if d]
        group['companies'] = _dedupe(group['companies'])
        group['item_names'] = _dedupe(group['item_names'])
        group['earliest_boe_date'] = min(dated) if dated else None
        result.append(group)
    return result


def boe_row_invoice_numbers(row_details, alloc_map, ext_map=None):
    """Union of the BOE's own free-text invoice(s), any invoice numbers
    matched via the reconciliation panel, and any external invoice marks."""
    boe = row_details.bill_of_entry
    numbers = split_invoice_numbers(boe.invoice_no if boe else None)
    for invoice_number in alloc_map.get(row_details.id, []):
        for piece in split_invoice_numbers(invoice_number):
            if piece not in numbers:
                numbers.append(piece)
    for invoice_number in (ext_map or {}).get(row_details.id, []):
        label = f"{invoice_number} (OTHER)"
        if label not in numbers:
            numbers.append(label)
    return numbers


class LicenseBalanceLedgerBuilder:
    """One entry point: `LicenseBalanceLedgerBuilder.build(license_obj)`."""

    # ------------------------------------------------------------------
    # Financial Ledger — bank-statement rows + summary
    # ------------------------------------------------------------------

    @staticmethod
    def build_financial_ledger(license_obj, alloc_map=None, ext_map=None, canonical_balance_map=None, canonical_data=None):
        """
        Returns `(rows, summary)`.

        `rows` is a list of plain dicts (see keys below), ALL merged into
        ONE chronologically-sorted sequence (not separate blocks per
        category): [Opening Balance — OMITTED once a Purchase trade exists,
        see below] -> [Licence Trade (Purchased) credits, BOE Utilisation
        (Pending Invoice) debits, Active Allotment debits, Licence Trade
        (Sold) debits — interleaved by date, tie-broken Purchase -> BOE
        Pending -> Allotment -> Sale on same-day entries] -> Current
        Balance.

        A licence with a Purchase trade (`summary['has_purchase']`) tells
        its story from that trading history, not the original DGFT-issued
        face value: no "Opening Balance" row is generated, and `running`
        starts at 0 so the first Purchase is the ledger's true first entry.
        A licence with NO Purchase (whether or not it has a Sale — see
        `summary['missing_purchase_warning']` for that anomaly) keeps the
        original opening-balance-anchored statement below: `running` starts
        at the licence's opening CIF and the Opening Balance row is emitted.

        EVERY BOE debit row with an unallocated remainder (`contributed >
        0`, from `get_debit_rows()` — the SAME annotated queryset
        `calculate_debit()` sums) is shown as "BOE Utilisation (Pending
        Invoice)", regardless of whether the BOE happens to carry a
        free-text `invoice_no` or an `ExternalInvoiceLink` tag — those are
        informational annotations only and were PREVIOUSLY (incorrectly)
        treated as if they reconciled the debit, silently dropping it from
        both the display AND the running balance with nothing else picking
        it up. Only a REAL `InvoiceBOEAllocation` reduces `contributed`
        (and therefore removes the row here) — once fully allocated the
        row's `contributed` is 0 and it is skipped entirely, because its
        full amount is now represented by the matching SALE trade line's
        own row (see below): never both, never neither.

        A SALE trade line's debit is its line's FULL `cif_fc` — the SAME
        value `calculate_trade()` sums — not merely its unallocated
        remainder. Once a trade line has >=1 active `InvoiceBOEAllocation`,
        the matching `build_invoice_allocation_groups()` entry is attached
        to this SAME row as informational `children` (one per underlying
        BOE allocation — see that function's docstring) instead of being a
        separate top-level row: "once invoiced, show only the invoice
        transaction." `total_invoice_allocation_debit` (in `summary`) still
        reports how much of `total_trade_debit` is backed by a real
        allocation, purely informational.

        This is exactly the same combined rule `calculate_debit()` +
        `calculate_trade()` already use for the Balance Engine (unallocated
        BOE remainder + full SALE line, together summing every matched CIF
        exactly once) — `computed_balance` below and `calculate_balance()`
        can therefore never structurally drift; see `LicenseBalanceCalculator
        .calculate_balance`'s docstring for the credit-anchor side of this
        same unification.

        Active Allotment rows are unaffected: `get_allotment_rows()` itself
        already excludes any allotment with a BOE association
        (`AllotmentModel.is_boe`) at the query level — forcing its
        `contributed` to 0 — so `total_allotment_debit` here is already the
        corrected, BOE-association-excluded total.

        The Opening-Balance gate is keyed on `has_purchase` alone, not on
        `has_trading_activity` (`has_purchase or has_sale`) — a Sale-without-
        Purchase licence now also gets an Opening Balance row. Since
        `calculate_balance()`'s anchor for that same licence is
        `calculate_purchase_credit()` (zero, no Purchase line) rather than
        this row's `opening_balance`, the resulting gap is surfaced via this
        function's own `mismatched`/`difference` check below, rather than
        silently forcing the two to agree — consistent with how this
        function already treats `missing_purchase_warning` as a data
        problem to flag, not paper over.
        """
        from apps.license.services.balance_calculator import LicenseBalanceCalculator, quantize_2dp
        from apps.reconciliation.services.allocation_service import remaining_for_trade_line

        if alloc_map is None:
            alloc_map = boe_invoice_allocation_map(license_obj)
        if ext_map is None:
            ext_map = boe_external_invoice_map(license_obj)

        # Existence (not "has remaining/unmatched amount") — a fully-
        # allocated Sale trade line still represents a real sale event that
        # requires a purchase counterpart, and any Purchase trade line at
        # all is enough to treat this licence as "acquired via trading"
        # rather than via the original DGFT-issued opening balance.
        has_purchase = LicenseBalanceCalculator.get_purchase_trade_rows(license_obj).exists()
        has_sale = LicenseBalanceCalculator.get_trade_rows(license_obj).exists()
        has_trading_activity = has_purchase or has_sale
        missing_purchase_warning = {
            'show_warning': has_sale and not has_purchase,
            'message': (
                'Purchase invoice has not been created for this licence. '
                'Please create the Purchase invoice before the trading '
                'history can be fully reconciled.'
            ),
        }

        opening_balance = license_obj.opening_balance  # = calculate_credit(): total export CIF
        # Total raw CIF of BOE debits marked "hidden" (previous-owner
        # utilisation, see `OTH_INVOICE_MARKER`). Zero for every licence
        # with no hidden BOEs, which is what keeps this change additive/
        # backward-compatible (see this method's docstring).
        hidden_total = LicenseBalanceCalculator.calculate_hidden_boe_debit_total(license_obj)
        has_hidden = hidden_total > DEC_0
        # Needed for the Previous Owner Utilisation debit below whenever
        # has_hidden — computed unconditionally (cheap) so it's available
        # before the "Licence Trade (Purchased)" row loop further down,
        # which ALSO still renders its own row unconditionally (see that
        # loop — Purchase is never suppressed, even though this same CIF
        # is also subtracted here; see the docstring immediately below for
        # why both are correct at once).
        previous_owner_purchase_component = LicenseBalanceCalculator.calculate_purchase_credit(license_obj)
        rows = []
        sr = 1

        # 3-way Opening Balance gate, checked in this order:
        #   1. has_hidden -> the Opening Balance row is NEVER reduced (ALWAYS
        #      the full Original Licence CIF, credited at face value, shown
        #      regardless of has_purchase), followed immediately by a
        #      separate "Previous Owner Utilisation" DEBIT row = hidden_total
        #      + previous_owner_purchase_component. This row answers "how
        #      much of the original licence was no longer available before
        #      we became the owner" — Hidden BOEs (never ours) AND Purchased
        #      CIF (already bought from the previous owner, so no longer
        #      "available" from them either) both left that original pool.
        #      Licence Purchase is STILL a separate, independent financial
        #      event that answers a DIFFERENT question ("how much did OUR
        #      company acquire") — it re-enters the ledger unconditionally
        #      as its own "Licence Trade (Purchased)" credit row below,
        #      giving Purchase a net-zero effect on the running balance
        #      unless something else (typically a matching Sale) also
        #      touches the same CIF. See `LicenseBalanceCalculator.
        #      calculate_opening_balance`'s docstring for the identical
        #      formula, kept in lock-step so the two never diverge.
        #   2. else has_purchase -> unchanged: `running` starts at 0, no row
        #      (a licence with a Purchase trade tells its story from that
        #      trading history, not the original DGFT-issued face value).
        #   3. else -> unchanged: `running` starts at `opening_balance`, row
        #      shown with remarks='Licence Issued'.
        if has_hidden:
            running = opening_balance
            rows.append({
                'sr': sr, 'date': license_obj.license_date, 'type': 'Opening Balance',
                'document_number': license_obj.license_number or '-',
                'boe_number': None, 'boe_date': None, 'company': None, 'item_name': None,
                'invoice_numbers': [], 'qty': None, 'cif_usd': None, 'cif_inr': None,
                'credit': opening_balance, 'debit': DEC_0, 'running_balance': running,
                'remarks': 'Licence Issued', 'row_kind': 'opening',
            })
            sr += 1

            previous_owner_utilisation = hidden_total + previous_owner_purchase_component
            running = running - previous_owner_utilisation
            rows.append({
                'sr': sr, 'date': license_obj.license_date, 'type': 'Previous Owner Utilisation',
                'document_number': license_obj.license_number or '-',
                'boe_number': None, 'boe_date': None, 'company': None, 'item_name': None,
                'invoice_numbers': [], 'qty': None, 'cif_usd': None, 'cif_inr': None,
                'credit': DEC_0, 'debit': previous_owner_utilisation, 'running_balance': running,
                'remarks': 'Previous Owner Utilisation (Hidden BOEs + Licence Trade Purchased)',
                'row_kind': 'previous_owner_utilisation',
            })
            sr += 1
        elif has_purchase:
            running = DEC_0
        else:
            running = opening_balance
            rows.append({
                'sr': sr, 'date': license_obj.license_date, 'type': 'Opening Balance',
                'document_number': license_obj.license_number or '-',
                'boe_number': None, 'boe_date': None, 'company': None, 'item_name': None,
                'invoice_numbers': [], 'qty': None, 'cif_usd': None, 'cif_inr': None,
                'credit': opening_balance, 'debit': DEC_0, 'running_balance': running,
                'remarks': 'Licence Issued', 'row_kind': 'opening',
            })
            sr += 1

        # All four categories merged into ONE chronologically-sorted, tie-
        # broken sequence — Purchase(0) -> BOE Pending(1) -> Allotment(2) ->
        # Sale(3) on same-day entries — rather than four separate sequential
        # blocks, so same-day transactions across categories interleave
        # correctly (see this method's docstring).
        dated_entries = []  # (sort_date, tie_rank, tie_key, entry_dict)

        # ---- Licence Trade (Purchased) — full credit, unconditional, an
        # independent financial event ALWAYS shown as its own row (never
        # suppressed/netted — see the opening-balance gate above: Hidden
        # BOE Utilisation and Licence Purchase are two separate events) ----
        purchase_rows = (
            LicenseBalanceCalculator.get_purchase_trade_rows(license_obj)
            .select_related('trade__from_company', 'sr_number')
            .prefetch_related('sr_number__items')
        )
        total_purchase_credit = DEC_0
        for p_row in purchase_rows:
            trade = p_row.trade
            credit = p_row.cif_fc or DEC_0
            if credit <= DEC_0:
                continue
            total_purchase_credit += credit
            date = trade.invoice_date if trade else None
            dated_entries.append((date or _date.max, 0, trade.invoice_number if trade else '', {
                'type': 'Licence Trade (Purchased)',
                'document_number': trade.invoice_number if trade else '-',
                'boe_number': None, 'boe_date': None,
                'company': trade.from_company.name if (trade and trade.from_company) else '-',
                'item_name': item_display_name(p_row.sr_number),
                'invoice_numbers': split_invoice_numbers(trade.invoice_number if trade else None),
                'qty': p_row.qty_kg if p_row.mode == p_row.MODE_QTY else None,
                'cif_usd': None, 'cif_inr': None,
                'credit': credit, 'debit': DEC_0,
                'remarks': 'Licence Purchased', 'row_kind': 'trade_purchase',
                'trade_id': trade.id if trade else None,
            }))

        # ---- BOE Utilisation (Pending Invoice) — unallocated remainder ----
        # A BOE with an active allocation contributes ONLY its allocated
        # slice to `contributed` (see get_debit_rows/calculate_debit) — once
        # fully allocated, contributed == 0 and the row carries no further
        # debit, so it is skipped here entirely (its full amount is now
        # represented by the matching SALE trade line's own row below).
        # Shown regardless of any free-text `invoice_no`/external-invoice
        # tag — those are informational annotations only, never a real
        # reconciliation, and must never hide a real outstanding debit.
        boe_rows = (
            LicenseBalanceCalculator.get_debit_rows(license_obj)
            .select_related('bill_of_entry__company', 'sr_number')
            .prefetch_related('sr_number__items')
        )
        total_boe_debit = DEC_0
        for row in boe_rows:
            boe = row.bill_of_entry
            debit = row.contributed
            if debit <= DEC_0:
                continue
            total_boe_debit += debit

            invoices = boe_row_invoice_numbers(row, alloc_map, ext_map)
            remarks = 'Awaiting Invoice'
            if debit < row.cif_fc:
                remarks = f"{remarks} | Reconciled ${row.cif_fc - debit:,.2f} via Trade"

            boe_date = boe.bill_of_entry_date if boe else None
            dated_entries.append((boe_date or _date.max, 1, boe.bill_of_entry_number if boe else '', {
                'type': 'BOE Utilisation (Pending Invoice)',
                'document_number': boe.bill_of_entry_number if boe else '-',
                'boe_number': boe.bill_of_entry_number if boe else '-',
                'boe_date': boe_date,
                'company': boe.company.name if (boe and boe.company) else '-',
                'item_name': item_display_name(row.sr_number, fallback=(boe.product_name if boe else '')),
                'invoice_numbers': invoices,
                'qty': row.qty, 'cif_usd': row.cif_fc, 'cif_inr': row.cif_inr,
                'credit': DEC_0, 'debit': debit,
                'remarks': remarks, 'row_kind': 'boe', 'status': 'Pending Invoice',
                'row_details_id': row.id,
            }))

        # ---- Active Allotment — outstanding commitment, no BOE yet ----
        # `get_allotment_rows()` already excludes any allotment with
        # `is_boe=True` at the query level (forces `contributed=0`, which
        # the `contributed__gt=DEC_0` filter below then drops entirely) — so
        # every row reaching this loop is already guaranteed to have no BOE
        # association.
        allot_rows = (
            LicenseBalanceCalculator.get_allotment_rows(license_obj)
            .filter(contributed__gt=DEC_0)
            .select_related('allotment__company', 'item')
            .prefetch_related('item__items')
        )
        total_allotment_debit = DEC_0
        for a_row in allot_rows:
            allotment = a_row.allotment
            debit = a_row.contributed
            total_allotment_debit += debit
            date = allotment.estimated_arrival_date if allotment else None
            dated_entries.append((date or _date.max, 2, f"ALT-{allotment.id}" if allotment else '', {
                'type': 'Active Allotment',
                'document_number': f"ALT-{allotment.id}" if allotment else '-',
                'boe_number': None, 'boe_date': None,
                'company': allotment.company.name if (allotment and allotment.company) else '-',
                'item_name': item_display_name(a_row.item, fallback=(allotment.item_name if allotment else '')),
                'invoice_numbers': split_invoice_numbers(allotment.invoice if allotment else None),
                'qty': a_row.qty, 'cif_usd': None, 'cif_inr': None,
                'credit': DEC_0, 'debit': debit,
                'remarks': 'Outstanding Commitment', 'row_kind': 'allotment',
                'allotment_item_id': a_row.id,
            }))

        # ---- Licence Trade (Sold) — full debit, with allocation drill-down ----
        # A SALE trade line debits its FULL cif_fc — the same value
        # `calculate_trade()` sums — never merely its unallocated remainder:
        # the matching BOE's own remainder is already excluded above (its
        # `contributed` nets out whatever this trade line has linked to
        # it), so together they debit the licence exactly once per CIF,
        # matched or not (see this method's docstring). Any active
        # `InvoiceBOEAllocation` group for this trade line is attached as
        # informational `children` (never summed) so a matched invoice
        # still shows which BOEs back it — "once invoiced, show only the
        # invoice transaction," not a separate top-level "BOE Allocation" row.
        #
        # A BOE merely TAGGED to this trade (legacy `.boes` M2M) but not yet
        # formally allocated is ALSO folded into this same row — reusing
        # `find_boe_allocation_candidates`/`reconcile_trade_boe_links`
        # (`apps.reconciliation.services.boe_link_reconciler`, the exact
        # lookup the reconciliation panel/backfill command already trust) —
        # so the Financial Ledger is an accounting ledger (one financial
        # event per BOE, ever) rather than a reconciliation report: a CIF
        # mismatch between the BOE and the invoice is surfaced as
        # `mismatch_warning` on THIS row, never as a second debit-bearing
        # "BOE Utilisation (Pending Invoice)" row (already guaranteed by
        # `get_debit_rows()`'s widened exclusion above — this section only
        # adds the display-side BOE numbers/warning, no new debit math).
        from apps.reconciliation.services.boe_link_reconciler import find_boe_allocation_candidates, reconcile_trade_boe_links

        groups_by_trade_line = {
            group['trade_line'].id: group for group in build_invoice_allocation_groups(license_obj)
        }
        total_invoice_allocation_debit = sum(
            (g['total_cif_fc'] for g in groups_by_trade_line.values()), DEC_0
        )
        sale_rows = (
            LicenseBalanceCalculator.get_trade_rows(license_obj)
            .select_related('trade__to_company', 'sr_number')
            .prefetch_related('sr_number__items')
        )

        # One `reconcile_trade_boe_links` (dry-run, read-only) call per
        # distinct trade — cached so a trade with several lines for this
        # licence isn't re-queried per line.
        recon_cache = {}

        def _recon_result_for(t_row):
            trade = t_row.trade
            if trade is None:
                return None
            if trade.id not in recon_cache:
                recon_cache[trade.id] = {
                    r['trade_line_id']: r for r in reconcile_trade_boe_links(trade, dry_run=True)
                }
            return recon_cache[trade.id].get(t_row.id)

        total_trade_debit = DEC_0
        for t_row in sale_rows:
            trade = t_row.trade
            debit = t_row.cif_fc or DEC_0
            if debit <= DEC_0:
                continue
            total_trade_debit += debit

            group = groups_by_trade_line.get(t_row.id)
            children = []
            linked_boe_numbers = list(group['boe_numbers']) if group else []
            linked_boe_dates = list(group['boe_dates']) if group else []
            if group:
                # Informational only — never carries its own credit/debit/
                # running_balance (the parent row above already IS the
                # accounting impact).
                for alloc in group['allocations']:
                    boe = alloc.row_details.bill_of_entry
                    fully_matched = alloc.allocated_cif_fc >= alloc.row_details.cif_fc
                    children.append({
                        'type': 'BOE', 'row_kind': 'boe_child',
                        'boe_number': boe.bill_of_entry_number if boe else '-',
                        'boe_date': boe.bill_of_entry_date if boe else None,
                        'company': boe.company.name if (boe and boe.company) else '-',
                        'item_name': item_display_name(alloc.row_details.sr_number),
                        'invoice_numbers': split_invoice_numbers(trade.invoice_number if trade else None),
                        'qty': alloc.allocated_qty, 'cif_usd': alloc.allocated_cif_fc, 'cif_inr': alloc.allocated_cif_inr,
                        'status': 'Matched' if fully_matched else 'Partially Matched',
                        'remarks': 'Fully allocated' if fully_matched else 'Partially allocated — remainder unmatched',
                        'row_details_id': alloc.row_details_id, 'allocation_id': alloc.id,
                        'credit': None, 'debit': None, 'running_balance': None,
                    })

            # Legacy-tagged (not-yet-formally-allocated) BOEs, from the
            # SAME candidate lookup `get_debit_rows()`'s exclusion just used
            # — never a second calculation, purely for display here.
            mismatch_warning = None
            recon_result = _recon_result_for(t_row)
            if recon_result and recon_result['status'] in ('auto_migrated', 'mismatch', 'ambiguous'):
                candidates = find_boe_allocation_candidates(t_row)
                for candidate in candidates:
                    boe = candidate.bill_of_entry
                    number = boe.bill_of_entry_number if boe else '-'
                    if number not in linked_boe_numbers:
                        linked_boe_numbers.append(number)
                        linked_boe_dates.append(boe.bill_of_entry_date if boe else None)
                if recon_result['status'] in ('mismatch', 'ambiguous'):
                    boe_cif_total = sum((c.cif_fc for c in candidates), DEC_0)
                    _, invoice_cif, _ = remaining_for_trade_line(t_row)
                    mismatch_warning = {
                        'show_warning': True,
                        'status': recon_result['status'],
                        'boe_cif': boe_cif_total,
                        'invoice_cif': invoice_cif,
                        'difference': abs(boe_cif_total - invoice_cif),
                        'message': (
                            'CIF Mismatch — Requires Review' if recon_result['status'] == 'mismatch'
                            else 'Multiple BOEs Linked — Requires Review'
                        ),
                    }

            if mismatch_warning:
                # Spelled out with figures (not just the headline message)
                # since PDF/Excel have no interactive expandable detail —
                # the UI renders `mismatch_warning`'s structured fields
                # directly instead of parsing this string.
                remarks = (
                    f"⚠ {mismatch_warning['message']}: BOE ${mismatch_warning['boe_cif']:,.2f} vs "
                    f"Invoice ${mismatch_warning['invoice_cif']:,.2f} "
                    f"(Δ ${mismatch_warning['difference']:,.2f})"
                )
            elif group:
                boe_count = len(linked_boe_numbers)
                remarks = 'Matched Invoice(s)' if boe_count == 1 else f"Invoice allocated to {boe_count} BOE(s)"
            elif linked_boe_numbers:
                remarks = 'Matched Invoice(s)'
            else:
                remarks = 'Reconciled Sale'

            earliest_linked_date = min((d for d in linked_boe_dates if d), default=None)
            date = trade.invoice_date if trade else None
            dated_entries.append((date or _date.max, 3, trade.invoice_number if trade else '', {
                'type': 'Licence Trade (Sold)',
                'document_number': trade.invoice_number if trade else '-',
                # Comma-joined display string of every linked BOE (formal
                # allocation + legacy-tagged), regardless of reconciliation
                # status — `None` (renders "—") only when nothing is linked
                # at all.
                'boe_number': ', '.join(linked_boe_numbers) if linked_boe_numbers else None,
                'boe_date': earliest_linked_date,
                'boe_date_display': (
                    ', '.join(d.strftime('%d-%m-%Y') if d else '-' for d in linked_boe_dates)
                    if linked_boe_dates else None
                ),
                'company': trade.to_company.name if (trade and trade.to_company) else '-',
                'item_name': item_display_name(t_row.sr_number),
                'invoice_numbers': split_invoice_numbers(trade.invoice_number if trade else None),
                'qty': t_row.qty_kg if t_row.mode == t_row.MODE_QTY else None,
                'cif_usd': None, 'cif_inr': None,
                'credit': DEC_0, 'debit': debit,
                'remarks': remarks, 'row_kind': 'trade',
                'linked_boe_numbers': linked_boe_numbers,
                'linked_boe_dates': [d.isoformat() if d else None for d in linked_boe_dates],
                'trade_line_id': t_row.id,
                'trade_id': trade.id if trade else None,
                'expandable': bool(children),
                'children': children,
                'mismatch_warning': mismatch_warning,
            }))

        dated_entries.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
        for sort_date, _tie_rank, _tie_key, entry in dated_entries:
            running += entry['credit'] - entry['debit']
            entry['sr'] = sr
            entry['date'] = None if sort_date == _date.max else sort_date
            entry['running_balance'] = running
            rows.append(entry)
            sr += 1

        # The Financial Ledger's OWN row-by-row `running` must agree with
        # the standalone `calculate_financial_balance` pure function — the
        # SAME formula computed two independent ways (see that method's
        # docstring, verified 0 mismatches across the full portfolio). NOT
        # `calculate_balance()`/`calculate_customs_balance()` (Customs) —
        # those are DELIBERATELY expected to diverge for a hidden-BOE
        # licence and are surfaced separately (see `build_reconciliation_
        # summary`'s `customs_ledger_balance`/`previous_owner_utilisation`,
        # never folded into THIS mismatch check).
        engine_balance = LicenseBalanceCalculator.calculate_financial_balance(license_obj)
        # OD-01: signed — negative = over-utilised, never floored.
        computed_balance = quantize_2dp(running)

        # OD-10 (owner decision 2026-11-15): the Current Balance row is the
        # Balance Engine figure (computed row-by-row above, cross-checked
        # against `engine_balance`). The canonical dataset's
        # `license_running_balance` is a TRADE-ONLY total (opening +
        # purchases - sales; no BOE/allotment term). Phase 4E-D (7fd7104d)
        # used it to overwrite this row, inflating the balance of every
        # BOE/allotment-utilised licence. It is exposed separately as
        # `trade_running_balance` and never replaces the Current Balance.
        trade_running_balance = (
            quantize_2dp(canonical_data.get('license_running_balance', DEC_0))
            if canonical_data is not None else None
        )

        difference = abs(computed_balance - engine_balance)
        mismatched = difference > TOLERANCE

        rows.append({
            'sr': sr, 'date': None, 'type': 'Current Balance',
            'document_number': None, 'boe_number': None, 'boe_date': None,
            'company': None, 'item_name': None, 'invoice_numbers': [],
            'qty': None, 'cif_usd': None, 'cif_inr': None,
            'credit': DEC_0, 'debit': DEC_0, 'running_balance': computed_balance,
            'remarks': 'Balance Engine' if not mismatched else f"MISMATCH vs Balance Engine (Δ ${difference:,.2f})",
            'row_kind': 'final', 'mismatched': mismatched,
        })

        summary = {
            'opening_balance': opening_balance,
            'hidden_boe_total': hidden_total,
            # `hidden_total + previous_owner_purchase_component` when
            # has_hidden, else 0 — the exact debit rendered as the
            # "Previous Owner Utilisation" row above. Licence Purchase
            # ALSO still appears separately as its own credit (see
            # `total_purchase_credit` below) — see the opening-balance
            # gate's docstring for why both are correct simultaneously.
            'previous_owner_utilisation': (hidden_total + previous_owner_purchase_component) if has_hidden else DEC_0,
            'total_boe_debit': total_boe_debit,
            'total_invoice_allocation_debit': total_invoice_allocation_debit,
            'total_allotment_debit': total_allotment_debit,
            'total_purchase_credit': total_purchase_credit,
            'total_trade_debit': total_trade_debit,
            'computed_balance': computed_balance,
            'engine_balance': engine_balance,
            # Additive (OD-10): trade-only running total, labelled separately.
            # None when no canonical dataset was supplied.
            'trade_running_balance': trade_running_balance,
            # Additive (OD-01): explicit over-utilisation flag for the signed
            # `computed_balance` (negative = utilised more than available).
            'is_over_utilised': computed_balance < DEC_0,
            'difference': difference,
            'mismatched': mismatched,
            'tolerance': TOLERANCE,
            # Whether this ledger has ANY Purchase or Sale trade activity at
            # all — informational only; the Financial Ledger section is
            # always rendered now (an Opening-Balance-only ledger is a
            # meaningful statement for a never-traded licence, not nothing).
            'has_trading_activity': has_trading_activity,
            'has_purchase': has_purchase,
            'has_sale': has_sale,
            # Shown as a banner above the ledger instead of a fabricated
            # Opening Balance row when a Sale exists with no matching
            # Purchase — never shown otherwise.
            'missing_purchase_warning': missing_purchase_warning,
        }
        return rows, summary

    # ------------------------------------------------------------------
    # Customs Ledger — running CUSTOMS utilisation statement
    # ------------------------------------------------------------------

    @staticmethod
    def build_customs_ledger(license_obj, show_hidden=False, canonical_balance_map=None, canonical_data=None):
        """
        A SEPARATE running-balance statement from `build_financial_ledger`,
        representing raw customs utilisation: every BOE debits the licence
        at its FULL `cif_fc`, unconditionally — regardless of whether that
        BOE has since been matched to an invoice via `InvoiceBOEAllocation`.

        This is intentional, not a bug: the Customs Ledger answers "what
        physically came through customs against this licence" (the
        Customs/Accounts view); the Financial Ledger answers "how has that
        been reconciled financially" (it uses the allocation-adjusted
        `contributed` amount specifically to avoid double-counting against
        `calculate_trade()`'s SALE-line debit — see that method's
        docstring). The two are expected to land on the same final number
        ONLY when every BOE/invoice relationship on this licence is fully
        reconciled with no dangling remainder on either side; whenever they
        diverge, that gap IS the actionable reconciliation signal this
        workspace exists to surface (see `build_reconciliation_summary`,
        which now compares Financial vs Customs vs Balance Engine
        three-way) — never silently forced to match.

        The Final "Current Balance" row's `running_balance` is always the
        live Balance Engine value itself (the authoritative anchor a reader
        can trust at a glance); THIS ledger's own accumulated total is
        returned separately as `summary['computed_balance']` for explicit
        side-by-side comparison in the Customs Summary.

        "Pending Allotment" rows: `get_allotment_rows()` already excludes any
        allotment with a BOE association (`AllotmentModel.is_boe`) at the
        query level (forces `contributed=0`, dropped by the
        `contributed__gt=DEC_0` filter below), so `total_pending_allotment_
        cif` here is already the corrected, BOE-association-excluded total —
        there is no separate row ever hidden in this loop. BOE rows are
        unrelated to this and continue to display and debit unconditionally,
        exactly as before.

        `show_hidden` affects ONLY which rows are returned — it NEVER
        changes any total. Hidden (previous-owner) BOE debit rows are
        ALWAYS fetched (`get_debit_rows(..., include_hidden=True)`,
        unconditionally) and ALWAYS folded into `total_boe_cif`/`running`/
        `computed_balance`: the Customs Ledger is the permanent, literal
        audit trail of "every physical BOE that came through customs
        against this licence, hidden or not" — Available Customs Balance
        is always `Original Licence CIF - Total BOE Utilisation (hidden +
        visible) - Pending Allotments`, full stop. `show_hidden=False`
        (default) simply drops hidden rows from the returned `rows` list
        afterward (each remaining row keeps the SAME `running_balance` it
        would have had with hidden rows shown — the toggle never
        recomputes anything, it only changes what's visible); `show_hidden
        =True` includes them, flagged via `is_hidden`/`hidden_reason`. This
        is deliberately more literal than the Financial Ledger/Balance
        Engine (`calculate_balance`, `calculate_financial_balance`, both of
        which always exclude hidden BOEs) — the two ledgers are EXPECTED to
        diverge by exactly the hidden BOE total, and that gap is the
        reconciliation signal this workspace surfaces (see this docstring's
        opening paragraphs), never silently forced to match. The Final
        "Current Balance" row's `running_balance` still always anchors on
        the live `engine_balance` regardless of `show_hidden`.
        """
        from django.db.models import Count
        from apps.license.services.balance_calculator import LicenseBalanceCalculator, quantize_2dp
        from apps.bill_of_entry.models import RowDetails, genuinely_hidden_boe_ids

        opening_balance = license_obj.opening_balance
        rows = []
        sr = 1
        running = opening_balance

        rows.append({
            'sr': sr, 'date': license_obj.license_date, 'type': 'Opening Balance',
            'document_number': license_obj.license_number or '-',
            'boe_number': None, 'boe_date': None, 'company': None, 'item_name': None,
            'invoice_numbers': [], 'qty': None, 'cif_usd': None, 'cif_inr': None,
            'credit': opening_balance, 'debit': DEC_0, 'running_balance': running,
            'status': '-', 'remarks': 'Licence Issued', 'row_kind': 'customs_opening',
        })
        sr += 1

        # BOE Invoice Status Consistency rule: "Matched" here is BOE-level,
        # the SAME `resolve_boes_represented_by_invoice` set `calculate_
        # debit()`/`get_debit_rows` use to exclude a represented BOE's
        # rows — every row on a represented BOE shows "Matched" here,
        # regardless of which licence item it belongs to, so the Customs
        # Ledger's status label can never say "Unmatched" for a row the
        # Financial Ledger has already excluded as invoiced (and vice
        # versa). Unlike the Financial Ledger, partial vs full match
        # doesn't change what's debited here (always the full cif_fc,
        # unconditionally) — only the displayed status.
        matched_boe_ids = LicenseBalanceCalculator.resolve_boes_represented_by_invoice(license_obj)

        boe_rows = list(
            # Always includes hidden rows regardless of `show_hidden` — see
            # this method's docstring: totals must never change with the
            # toggle, only which rows are returned (filtered below).
            LicenseBalanceCalculator.get_debit_rows(license_obj, include_hidden=True)
            .select_related('bill_of_entry__company', 'sr_number')
            .prefetch_related('sr_number__items')
            .order_by('bill_of_entry__bill_of_entry_date', 'bill_of_entry__bill_of_entry_number')
        )
        # How many DISTINCT licences each BOE on this page touches (across
        # ALL its RowDetails rows, not just this licence's) — purely
        # informational, for the frontend's optional "this BOE affects N
        # licences" note on the Hide confirmation dialog. ONE extra grouped
        # query for the whole page, not one per BOE.
        boe_ids_on_page = {row.bill_of_entry_id for row in boe_rows if row.bill_of_entry_id}
        licenses_per_boe = {
            r['bill_of_entry_id']: r['n']
            for r in (
                RowDetails.objects.filter(bill_of_entry_id__in=boe_ids_on_page)
                .values('bill_of_entry_id')
                .annotate(n=Count('sr_number__license_id', distinct=True))
            )
        } if boe_ids_on_page else {}
        # Genuinely-hidden BOEs on this page, per audit trail — see
        # `annotate_and_exclude_hidden`'s docstring: a bare `invoice_no ==
        # "OTH"` match alone isn't reliable (collides with ~35-40% of real
        # BOEs carrying "OTH" as unrelated legacy free-text data). One
        # bulk query for the whole page, not one per row.
        hidden_boe_ids_on_page = genuinely_hidden_boe_ids(boe_ids_on_page)

        total_boe_cif = DEC_0
        for row in boe_rows:
            boe = row.bill_of_entry
            debit = row.cif_fc  # FULL amount — unconditional, see docstring.
            total_boe_cif += debit
            running -= debit
            matched = bool(boe and boe.id in matched_boe_ids)
            # Hidden = genuinely hidden per `hidden_boe_ids_on_page` (BOE-
            # level, audit-trail-backed — see that variable's comment) —
            # only ever True when show_hidden=True (get_debit_rows
            # excludes hidden rows entirely otherwise) — lets the UI
            # visually distinguish previous-owner rows when the toggle is
            # on. No stored "reason" field any more (no new columns) — a
            # fixed descriptive string instead.
            is_hidden = bool(boe and boe.id in hidden_boe_ids_on_page)

            rows.append({
                'sr': sr,
                'date': boe.bill_of_entry_date if boe else None,
                'type': 'BOE',
                'document_number': boe.bill_of_entry_number if boe else '-',
                'boe_number': boe.bill_of_entry_number if boe else '-',
                'boe_date': boe.bill_of_entry_date if boe else None,
                'company': boe.company.name if (boe and boe.company) else '-',
                'item_name': item_display_name(row.sr_number, fallback=(boe.product_name if boe else '')),
                # RowDetails is attached to the authoritative import source
                # row, so this is the actual licence SR number (never an
                # inferred product/BOE sequence).
                'license_sr_no': row.sr_number.serial_number if row.sr_number_id else None,
                'invoice_numbers': [],
                'qty': row.qty, 'cif_usd': row.cif_fc, 'cif_inr': row.cif_inr,
                'credit': DEC_0, 'debit': debit, 'running_balance': running,
                'status': 'Matched' if matched else 'Unmatched',
                'remarks': 'Matched to Invoice' if matched else '-',
                'row_kind': 'customs_boe', 'row_details_id': row.id,
                'is_hidden': is_hidden,
                'hidden_reason': 'Previous Owner (invoice_no=OTH)' if is_hidden else '',
                # The actual BillOfEntryModel PK — needed by the frontend's
                # hide-boe/restore-boe actions (those endpoints take `boe_id`,
                # NOT `row_details_id`/`boe_number`, since a BOE number alone
                # isn't globally unique and row_details_id is a different
                # model's PK). `boe` is already null-guarded above.
                'bill_of_entry_id': boe.id if boe else None,
                # Raw `invoice_no` — the frontend needs this BEFORE calling
                # hide-boe to decide which of the 3 cases applies (blank ->
                # single-click, already "OTH" -> single-click, anything
                # else -> confirm first). Never `OTH_INVOICE_MARKER` unless
                # `is_hidden` is also True, by construction.
                'boe_invoice_no': boe.invoice_no if boe else None,
                # How many DISTINCT licences this BOE touches in total
                # (never just "on this ledger") — purely informational, for
                # the frontend's optional "this BOE affects N licences"
                # note before Hide. Never blocks or refuses anything (see
                # `apps.bill_of_entry.services.boe_service`'s module
                # docstring).
                'licenses_count': licenses_per_boe.get(boe.id, 1) if boe else 1,
            })
            sr += 1

        # Snapshot for the "Remaining After BOE" step of the Available
        # Balance flow (Original CIF -> (-) Total BOE CIF -> Remaining After
        # BOE -> (-) Pending Allotment CIF -> Available Balance) — `running`
        # at this exact point, before any allotment debit is applied.
        remaining_after_boe = running

        allot_rows = (
            LicenseBalanceCalculator.get_allotment_rows(license_obj)
            .filter(contributed__gt=DEC_0)
            .select_related('allotment__company', 'item')
            .prefetch_related('item__items')
            .order_by('allotment__estimated_arrival_date')
        )
        # `get_allotment_rows()` already excludes any allotment with
        # `is_boe=True` at the query level (see docstring above) — every row
        # reaching this loop is already guaranteed to have no BOE
        # association, so no further per-row filtering is needed here.
        total_pending_allotment_cif = DEC_0
        for a_row in allot_rows:
            allotment = a_row.allotment
            debit = a_row.contributed
            total_pending_allotment_cif += debit
            running -= debit

            rows.append({
                'sr': sr,
                'date': allotment.estimated_arrival_date if allotment else None,
                'type': 'Pending Allotment',
                'document_number': f"ALT-{allotment.id}" if allotment else '-',
                'boe_number': None, 'boe_date': None,
                'company': allotment.company.name if (allotment and allotment.company) else '-',
                'item_name': item_display_name(a_row.item, fallback=(allotment.item_name if allotment else '')),
                'invoice_numbers': [],
                'qty': a_row.qty, 'cif_usd': a_row.contributed, 'cif_inr': None,
                'credit': DEC_0, 'debit': debit, 'running_balance': running,
                'status': 'Pending', 'remarks': 'Awaiting BOE',
                'row_kind': 'customs_pending_allotment', 'allotment_item_id': a_row.id,
            })
            sr += 1

        # Customs Ledger's own `running` must always equal `calculate_
        # customs_balance()` exactly — the SAME "every BOE debits FULL
        # cif_fc, hidden or not" formula computed two independent ways
        # (see that method's docstring). NOT `calculate_balance()`, which
        # excludes hidden rows and would falsely "mismatch" here now that
        # this ledger's own total always includes them.
        engine_balance = LicenseBalanceCalculator.calculate_customs_balance(license_obj)
        computed_balance = quantize_2dp(running)
        computed_balance = computed_balance if computed_balance >= DEC_0 else DEC_0

        difference = abs(computed_balance - engine_balance)
        mismatched = difference > TOLERANCE

        rows.append({
            'sr': sr, 'date': None, 'type': 'Current Balance',
            'document_number': None, 'boe_number': None, 'boe_date': None,
            'company': None, 'item_name': None, 'invoice_numbers': [],
            'qty': None, 'cif_usd': None, 'cif_inr': None,
            'credit': DEC_0, 'debit': DEC_0,
            # Anchor: always the live engine value, not this ledger's own
            # (possibly-diverging) running total — see docstring.
            'running_balance': engine_balance,
            'status': 'Balance Engine',
            # OD-02: this is the CUSTOMS figure — never labelled "Available
            # CIF" (that name is reserved for `calculate_financial_balance`).
            'remarks': 'Customs Available CIF' if not mismatched else f"MISMATCH vs this ledger's own total (Δ ${difference:,.2f})",
            'row_kind': 'final', 'mismatched': mismatched,
        })

        summary = {
            'opening_balance': opening_balance,
            'total_boe_cif': total_boe_cif,
            'remaining_after_boe': remaining_after_boe,
            'total_pending_allotment_cif': total_pending_allotment_cif,
            'computed_balance': computed_balance,
            # OD-02 (additive): the same Customs figure as `computed_balance`
            # under its unambiguous business name. Deliberately NOT the
            # Available CIF (`calculate_financial_balance`, OD-01 signed);
            # keeps the customs engine's floor-at-0 unchanged (OD-01b open).
            'customs_available_cif': computed_balance,
            'engine_balance': engine_balance,
            'difference': difference,
            'mismatched': mismatched,
            'tolerance': TOLERANCE,
        }

        # Visibility-only filter, applied LAST: every total/running_balance
        # above is already computed from the full (hidden-inclusive) row
        # set, so dropping hidden rows here can never change a number that
        # survives into `summary` or any remaining row's `running_balance`
        # — exactly "toggle affects only visibility" (see docstring).
        if not show_hidden:
            rows = [r for r in rows if not r.get('is_hidden')]
        for display_sr, r in enumerate(rows, start=1):
            r['sr'] = display_sr

        return rows, summary

    # ------------------------------------------------------------------
    # Invoice <-> BOE relationships
    # ------------------------------------------------------------------

    @staticmethod
    def build_invoice_boe_relationships(license_obj):
        """
        One entry per SALE `LicenseTradeLine` ("invoice") belonging to this
        licence, with its matched `InvoiceBOEAllocation` rows (linked BOEs)
        and remaining qty/CIF still to be allocated. Plus one synthetic
        group per distinct external invoice number (BOEs marked via
        `mark_boe_as_external_invoice` with no system trade line).

        Invoice Linkage Rule (BOE-level, display/grouping ONLY — see
        `total_boes`/`invoiced_boes`/`pending_boes`/`fully_invoiced`
        below): once ANY `RowDetails` row of a physical BOE has an active
        `InvoiceBOEAllocation`, that WHOLE BOE is considered "Invoiced" for
        this grouping — a BOE is never shown as partially invoiced. This
        is DELIBERATELY separate from `calculate_debit()`/`get_debit_rows`
        (the actual Financial Balance math), which stays exactly per-row/
        per-allocation — see that annotation's own docstring for why: a
        BOE debiting two licence items, one matched and one not, must
        still charge the real, unmatched item's CIF against the balance;
        nothing here changes that. `total_boes`/`invoiced_boes`/
        `pending_boes` count DISTINCT physical BOEs (by `bill_of_entry_id`)
        seen across `linked_boes` (already-allocated) and `pending_boes_
        detail` (legacy-tagged candidates with remaining invoice-side
        capacity, from `find_boe_allocation_candidates` — the same
        candidate lookup `reconcile_trade_boe_links` itself trusts) —
        a BOE appearing in BOTH (one row allocated, a sibling row still a
        candidate) counts as Invoiced only, per the rule above.
        """
        from apps.reconciliation.models import ExternalInvoiceLink, InvoiceBOEAllocation
        from apps.reconciliation.services.allocation_service import remaining_for_trade_line
        from apps.reconciliation.services.boe_link_reconciler import find_boe_allocation_candidates
        from apps.license.services.balance_calculator import LicenseBalanceCalculator

        invoices = []
        trade_lines = (
            LicenseBalanceCalculator.get_trade_rows(license_obj)
            .select_related('trade__to_company', 'sr_number')
        )
        for line in trade_lines:
            trade = line.trade
            allocations = list(
                InvoiceBOEAllocation.objects.filter(
                    trade_line=line, status=InvoiceBOEAllocation.STATUS_ACTIVE, is_current=True,
                ).select_related('row_details__bill_of_entry')
            )
            remaining_qty, remaining_cif_fc, remaining_cif_inr = remaining_for_trade_line(line)

            # BOE-level Invoice Linkage Rule (display/grouping only — see
            # this method's docstring). `invoiced_boe_ids` wins over
            # `candidate` status whenever a BOE appears in both.
            invoiced_boe_ids = {
                alloc.row_details.bill_of_entry_id
                for alloc in allocations
                if alloc.row_details.bill_of_entry_id
            }
            candidate_rows = find_boe_allocation_candidates(line)
            pending_boes_detail = []
            pending_boe_ids = set()
            for candidate in candidate_rows:
                boe_id = candidate.bill_of_entry_id
                if not boe_id or boe_id in invoiced_boe_ids or boe_id in pending_boe_ids:
                    continue
                pending_boe_ids.add(boe_id)
                pending_boes_detail.append({
                    'row_details_id': candidate.id,
                    'bill_of_entry_id': boe_id,
                    'bill_of_entry_number': (
                        candidate.bill_of_entry.bill_of_entry_number if candidate.bill_of_entry else '-'
                    ),
                })
            total_boe_ids = invoiced_boe_ids | pending_boe_ids

            invoices.append({
                'kind': 'system',
                'trade_line_id': line.id,
                'invoice_number': trade.invoice_number if trade else '-',
                'supplier': trade.to_company.name if (trade and trade.to_company) else '-',
                'purchase_date': trade.invoice_date if trade else None,
                'invoice_qty': line.qty_kg,
                'invoice_cif': line.cif_fc,
                'matched_qty': (line.qty_kg or DEC_0) - remaining_qty,
                'matched_cif': line.cif_fc - remaining_cif_fc,
                'remaining_qty': remaining_qty,
                'remaining_cif': remaining_cif_fc,
                'status': 'FULLY_MATCHED' if remaining_cif_fc <= DEC_0 else (
                    'PARTIALLY_MATCHED' if allocations else 'UNMATCHED'
                ),
                'linked_boes': [
                    {
                        'allocation_id': alloc.id,
                        'row_details_id': alloc.row_details_id,
                        'bill_of_entry_id': alloc.row_details.bill_of_entry_id,
                        'bill_of_entry_number': (
                            alloc.row_details.bill_of_entry.bill_of_entry_number
                            if alloc.row_details.bill_of_entry else '-'
                        ),
                        'allocated_qty': alloc.allocated_qty,
                        'allocated_cif_fc': alloc.allocated_cif_fc,
                    }
                    for alloc in allocations
                ],
                # Licence Trade Group Rule — see this method's docstring.
                'total_boes': len(total_boe_ids),
                'invoiced_boes': len(invoiced_boe_ids),
                'pending_boes': len(pending_boe_ids),
                'fully_invoiced': len(pending_boe_ids) == 0 and len(total_boe_ids) > 0,
                'pending_boes_detail': pending_boes_detail,
            })

        # External invoices: group ACTIVE, current links by invoice_number.
        ext_groups = {}
        ext_links = ExternalInvoiceLink.objects.filter(
            row_details__sr_number__license=license_obj,
            status=ExternalInvoiceLink.STATUS_ACTIVE,
            is_current=True,
        ).select_related('row_details__bill_of_entry')
        for link in ext_links:
            group = ext_groups.setdefault(link.invoice_number, {
                'kind': 'external',
                'invoice_number': link.invoice_number,
                'supplier': None,
                'purchase_date': None,
                'invoice_qty': DEC_0,
                'invoice_cif': DEC_0,
                'matched_qty': DEC_0,
                'matched_cif': DEC_0,
                'remaining_qty': DEC_0,
                'remaining_cif': DEC_0,
                'status': 'EXTERNAL',
                'linked_boes': [],
            })
            group['invoice_qty'] += link.qty
            group['invoice_cif'] += link.cif_fc
            group['matched_qty'] += link.qty
            group['matched_cif'] += link.cif_fc
            group['linked_boes'].append({
                'link_id': link.id,
                'row_details_id': link.row_details_id,
                'bill_of_entry_id': link.row_details.bill_of_entry_id,
                'bill_of_entry_number': (
                    link.row_details.bill_of_entry.bill_of_entry_number
                    if link.row_details.bill_of_entry else '-'
                ),
                'allocated_qty': link.qty,
                'allocated_cif_fc': link.cif_fc,
            })

        # External invoices are, by definition, already fully resolved
        # (a human explicitly marked each linked BOE as invoiced) — so
        # every distinct BOE in `linked_boes` counts as Invoiced, none
        # Pending. Same field shape as the system-invoice groups above,
        # for a uniform Licence Trade Group Rule across both kinds.
        for group in ext_groups.values():
            distinct_boe_ids = {b['bill_of_entry_id'] for b in group['linked_boes'] if b['bill_of_entry_id']}
            group['total_boes'] = len(distinct_boe_ids)
            group['invoiced_boes'] = len(distinct_boe_ids)
            group['pending_boes'] = 0
            group['fully_invoiced'] = len(distinct_boe_ids) > 0
            group['pending_boes_detail'] = []

        invoices.extend(ext_groups.values())
        return invoices

    # ------------------------------------------------------------------
    # BOE <-> Allotment relationships
    # ------------------------------------------------------------------

    @staticmethod
    def build_boe_allotment_relationships(license_obj):
        """One entry per BOE debit row on this licence, with its matched
        `BOEAllotmentAllocation` rows (linked allotments) and remaining
        qty/CIF still available to source from an allotment."""
        from apps.reconciliation.models import BOEAllotmentAllocation
        from apps.reconciliation.services.allocation_service import remaining_for_row_details_allotment_side
        from apps.license.services.balance_calculator import LicenseBalanceCalculator

        boes = []
        rows = (
            LicenseBalanceCalculator.get_debit_rows(license_obj)
            .select_related('bill_of_entry__company', 'sr_number')
        )
        for row in rows:
            boe = row.bill_of_entry
            allocations = list(
                BOEAllotmentAllocation.objects.filter(
                    row_details=row, status=BOEAllotmentAllocation.STATUS_ACTIVE, is_current=True,
                ).select_related('allotment_item__allotment')
            )
            remaining_qty, remaining_cif_fc, remaining_cif_inr = remaining_for_row_details_allotment_side(row)
            boes.append({
                'row_details_id': row.id,
                'bill_of_entry_number': boe.bill_of_entry_number if boe else '-',
                'bill_of_entry_date': boe.bill_of_entry_date if boe else None,
                'company': boe.company.name if (boe and boe.company) else '-',
                'boe_qty': row.qty,
                'boe_cif': row.cif_fc,
                'matched_qty': (row.qty or DEC_0) - remaining_qty,
                'matched_cif': row.cif_fc - remaining_cif_fc,
                'remaining_qty': remaining_qty,
                'remaining_cif': remaining_cif_fc,
                'status': 'FULLY_SOURCED' if remaining_cif_fc <= DEC_0 else (
                    'PARTIALLY_SOURCED' if allocations else 'UNSOURCED'
                ),
                'linked_allotments': [
                    {
                        'allocation_id': alloc.id,
                        'allotment_item_id': alloc.allotment_item_id,
                        'allotment_number': (
                            f"ALT-{alloc.allotment_item.allotment_id}"
                            if alloc.allotment_item and alloc.allotment_item.allotment_id else '-'
                        ),
                        'allocated_qty': alloc.allocated_qty,
                        'allocated_cif_fc': alloc.allocated_cif_fc,
                    }
                    for alloc in allocations
                ],
            })
        return boes

    # ------------------------------------------------------------------
    # Reconciliation summary
    # ------------------------------------------------------------------

    @staticmethod
    def build_reconciliation_summary(license_obj, financial_summary, customs_summary=None):
        """
        Financial Ledger vs. the live Balance Engine — NOT a three-way
        comparison against the Customs Ledger any more. Financial Ledger
        and Customs Ledger represent different business concepts (Our
        Business Balance vs. the Customs Regulatory Balance) and are
        EXPECTED to diverge for a licence with hidden BOEs — comparing
        them as if they should match was the bug this method used to have.
        `balance_engine` is now `calculate_financial_balance` (the SAME
        formula `financial_ledger_balance` is built from, computed
        independently — see `build_financial_ledger`'s `engine_balance`
        docstring), so `difference`/`matched` reports a genuine internal
        calculation inconsistency ONLY, never the deliberate Financial-vs-
        Customs gap. `customs_ledger_balance`, `previous_owner_
        utilisation`, `hidden_boe_total`, and `pending_allotments` are
        surfaced separately, purely informational — never folded into
        `difference`.

        `customs_summary` is `build_customs_ledger()`'s own summary dict —
        when omitted (back-compat for callers that only need the financial
        side), falls back to `calculate_customs_balance()` (a live
        recomputation, not the denormalized `license_obj.balance_cif`,
        which is the Financial figure since `LicenseDetailsModel.
        get_balance_cif`'s redirect and would misrepresent "Customs" here).
        """
        financial_balance = financial_summary['computed_balance']
        engine_balance = financial_summary['engine_balance']
        tolerance = financial_summary['tolerance']
        if customs_summary is not None:
            customs_balance = customs_summary['computed_balance']
            pending_allotments = customs_summary['total_pending_allotment_cif']
        else:
            from apps.license.services.balance_calculator import LicenseBalanceCalculator
            customs_balance = LicenseBalanceCalculator.calculate_customs_balance(license_obj)
            pending_allotments = LicenseBalanceCalculator.calculate_allotment(license_obj)

        difference = abs(financial_balance - engine_balance)
        matched = difference <= tolerance

        return {
            'financial_ledger_balance': financial_balance,
            'customs_ledger_balance': customs_balance,
            # OD-02 (additive): same value as `customs_ledger_balance`, under
            # the unambiguous name shared with `customs_ledger.summary`.
            'customs_available_cif': customs_balance,
            'balance_engine': engine_balance,
            # Informational — never part of `difference`/`matched` above.
            'previous_owner_utilisation': financial_summary.get('previous_owner_utilisation', DEC_0),
            'hidden_boe_total': financial_summary.get('hidden_boe_total', DEC_0),
            'pending_allotments': pending_allotments,
            'difference': difference,
            'tolerance': tolerance,
            'matched': matched,
        }

    # ------------------------------------------------------------------
    # Timeline — real business-lifecycle events only, never fabricated
    # ------------------------------------------------------------------

    _TIMELINE_COLORS = {
        'purchase_trade': 'blue', 'sale_trade': 'blue',
        'allotment_created': 'orange',
        'boe_filed': 'green',
        'invoice_boe_reconciled': 'purple',
        'boe_allotment_reconciled': 'teal',
        'external_invoice_marked': 'purple',
        'manual_adjustment': 'grey',
        'reconciliation_action': 'grey',
    }

    @classmethod
    def build_timeline(cls, license_obj):
        """
        Chronological business-lifecycle timeline built ENTIRELY from real,
        persisted records — no synthesized or inferred events, and nothing
        included unless a real row backs it. Sourced from:
          - `LicenseTrade.created_on` (Purchase / Sale trade created) —
            one event per distinct trade header on this licence (a trade
            can carry several `LicenseTradeLine`s, but the header is the
            real recorded event; grouped, not repeated per line).
          - `AllotmentItems.created_on` (Allotment Created).
          - `RowDetails.created_on` (BOE Filed) — the debit posts at this
            same moment, so "Licence Debit Posted" is folded into this
            event's own remarks rather than synthesized as a second event.
          - `InvoiceBOEAllocation.created_on` (Invoice<->BOE Reconciled),
            grouped by trade line exactly like `build_invoice_allocation_
            groups` — one parent event per invoice, with one child event
            per underlying BOE allocation (hierarchical, same pattern as
            the Financial Ledger's consolidated rows).
          - `BOEAllotmentAllocation.created_on` (BOE<->Allotment
            Reconciled), grouped by BOE row — one parent per BOE, children
            per allotment allocation.
          - `ExternalInvoiceLink.created_on` (External Invoice Marked).
          - `ReconciliationLog` (every allocate/edit/reverse/mark-external/
            recalculate action already recorded by this workspace's own
            write endpoints) — this IS the existing audit trail; reused
            here as "Manual Adjustments" / reconciliation-action events,
            never duplicated into a second logging mechanism.

        Scope note: this system has no "Purchase Order" entity distinct
        from a PURCHASE-direction `LicenseTrade` — so "Purchase Order" is
        represented by that same trade record, not fabricated as a
        separate step. If a licence has no PURCHASE-direction trade at
        all, no such event appears (never inferred).
        """
        from django.db.models import Sum as _Sum

        from apps.reconciliation.models import BOEAllotmentAllocation, ExternalInvoiceLink, ReconciliationLog
        from apps.license.services.balance_calculator import LicenseBalanceCalculator
        from apps.trade.models import LicenseTrade

        def user_label(user):
            if not user:
                return None
            return getattr(user, 'get_full_name', lambda: None)() or getattr(user, 'username', None)

        dated = []  # (datetime_for_sort, event_dict)

        def add(dt, event_type, **fields):
            if dt is None:
                return
            event = {
                'event_type': event_type,
                'label': fields.pop('label'),
                'date': dt,
                'document_number': fields.get('document_number'),
                'company': fields.get('company'),
                'quantity': fields.get('quantity'),
                'cif': fields.get('cif'),
                'user': fields.get('user'),
                'status': fields.get('status', '-'),
                'remarks': fields.get('remarks', ''),
                'entity_reference': fields.get('entity_reference'),
                'event_source': fields.get('event_source'),
                'color': cls._TIMELINE_COLORS.get(event_type, 'grey'),
                'expandable': bool(fields.get('children')),
                'children': fields.get('children', []),
            }
            dated.append((dt, event))

        # ---- Trades (Purchase / Sale) — one event per trade header ----
        trades = (
            LicenseTrade.objects.filter(lines__sr_number__license=license_obj)
            .distinct()
            .select_related('to_company', 'from_company')
        )
        for trade in trades:
            is_purchase = trade.direction in (LicenseTrade.DIR_PURCHASE, LicenseTrade.DIR_COMMISSION_PURCHASE)
            line_totals = trade.lines.filter(sr_number__license=license_obj).aggregate(
                qty=_Sum('qty_kg'), cif=_Sum('cif_fc'),
            )
            add(
                trade.created_on, 'purchase_trade' if is_purchase else 'sale_trade',
                label='Purchase Invoice' if is_purchase else 'Invoice Recorded',
                document_number=trade.invoice_number or '-',
                company=(trade.from_company.name if trade.from_company else None) if is_purchase else (
                    trade.to_company.name if trade.to_company else None
                ),
                quantity=line_totals['qty'], cif=line_totals['cif'],
                user=user_label(getattr(trade, 'created_by', None)),
                status=trade.direction, remarks=f"{trade.get_direction_display()} trade recorded",
                entity_reference=f"trade:{trade.id}", event_source='LicenseTrade',
            )

        # ---- Allotments ----
        allot_items = (
            LicenseBalanceCalculator.get_allotment_rows(license_obj)
            .select_related('allotment__company', 'item')
        )
        for a_row in allot_items:
            allotment = a_row.allotment
            add(
                getattr(a_row, 'created_on', None), 'allotment_created', label='Allotment Created',
                document_number=f"ALT-{allotment.id}" if allotment else '-',
                company=allotment.company.name if (allotment and allotment.company) else None,
                quantity=a_row.qty, cif=a_row.cif_fc,
                user=user_label(getattr(a_row, 'created_by', None)),
                status='Active', remarks='Allotment recorded against this licence',
                entity_reference=f"allotment_item:{a_row.id}", event_source='AllotmentItems',
            )

        # ---- BOEs filed ----
        boe_rows = (
            LicenseBalanceCalculator.get_debit_rows(license_obj)
            .select_related('bill_of_entry__company', 'sr_number')
        )
        for row in boe_rows:
            boe = row.bill_of_entry
            add(
                getattr(row, 'created_on', None), 'boe_filed', label='BOE Filed',
                document_number=boe.bill_of_entry_number if boe else '-',
                company=boe.company.name if (boe and boe.company) else None,
                quantity=row.qty, cif=row.cif_fc,
                user=user_label(getattr(row, 'created_by', None)),
                status='Filed',
                remarks=f"Debits licence ${row.cif_fc:,.2f} (BOE date {boe.bill_of_entry_date if boe else '-'})",
                entity_reference=f"row_details:{row.id}", event_source='RowDetails',
            )

        # ---- Invoice <-> BOE reconciliation (hierarchical) ----
        for group in build_invoice_allocation_groups(license_obj):
            trade_line = group['trade_line']
            trade = trade_line.trade
            children = []
            for alloc in group['allocations']:
                boe = alloc.row_details.bill_of_entry
                children.append({
                    'event_type': 'invoice_boe_reconciled', 'label': 'BOE Allocation',
                    'date': alloc.created_on, 'document_number': boe.bill_of_entry_number if boe else '-',
                    'company': boe.company.name if (boe and boe.company) else None,
                    'quantity': alloc.allocated_qty, 'cif': alloc.allocated_cif_fc,
                    'user': user_label(alloc.created_by), 'status': alloc.status,
                    'remarks': alloc.notes or 'Matched to invoice',
                    'entity_reference': f"invoice_boe_allocation:{alloc.id}", 'event_source': 'InvoiceBOEAllocation',
                    'color': cls._TIMELINE_COLORS['invoice_boe_reconciled'],
                })
            latest = max((a.created_on for a in group['allocations']), default=None)
            add(
                latest, 'invoice_boe_reconciled', label='Invoice ↔ BOE Reconciled',
                document_number=trade.invoice_number if trade else '-',
                company=trade.to_company.name if (trade and trade.to_company) else None,
                quantity=group['total_qty'], cif=group['total_cif_fc'],
                status='Reconciled',
                remarks=f"Matched to {len(group['boe_numbers'])} BOE(s)",
                entity_reference=f"trade_line:{trade_line.id}", event_source='InvoiceBOEAllocation',
                children=children,
            )

        # ---- BOE <-> Allotment reconciliation (hierarchical) ----
        allotment_allocations = (
            BOEAllotmentAllocation.objects.filter(
                row_details__sr_number__license=license_obj,
                status=BOEAllotmentAllocation.STATUS_ACTIVE, is_current=True,
            ).select_related('row_details__bill_of_entry__company', 'allotment_item__allotment__company')
        )
        by_row_details = {}
        for alloc in allotment_allocations:
            by_row_details.setdefault(alloc.row_details_id, []).append(alloc)
        for row_details_id, allocs in by_row_details.items():
            boe = allocs[0].row_details.bill_of_entry
            children = []
            for alloc in allocs:
                allotment = alloc.allotment_item.allotment
                children.append({
                    'event_type': 'boe_allotment_reconciled', 'label': 'Allotment Allocation',
                    'date': alloc.created_on,
                    'document_number': f"ALT-{allotment.id}" if allotment else '-',
                    'company': allotment.company.name if (allotment and allotment.company) else None,
                    'quantity': alloc.allocated_qty, 'cif': alloc.allocated_cif_fc,
                    'user': user_label(alloc.created_by), 'status': alloc.status,
                    'remarks': alloc.notes or 'Sourced from allotment',
                    'entity_reference': f"boe_allotment_allocation:{alloc.id}", 'event_source': 'BOEAllotmentAllocation',
                    'color': cls._TIMELINE_COLORS['boe_allotment_reconciled'],
                })
            latest = max((a.created_on for a in allocs), default=None)
            add(
                latest, 'boe_allotment_reconciled', label='BOE ↔ Allotment Reconciled',
                document_number=boe.bill_of_entry_number if boe else '-',
                company=boe.company.name if (boe and boe.company) else None,
                quantity=sum((a.allocated_qty for a in allocs), DEC_0),
                cif=sum((a.allocated_cif_fc for a in allocs), DEC_0),
                status='Reconciled', remarks=f"Sourced from {len(allocs)} allotment(s)",
                entity_reference=f"row_details:{row_details_id}", event_source='BOEAllotmentAllocation',
                children=children,
            )

        # ---- External invoice marks ----
        for link in ExternalInvoiceLink.objects.filter(
            row_details__sr_number__license=license_obj,
        ).select_related('row_details__bill_of_entry__company'):
            boe = link.row_details.bill_of_entry
            add(
                link.created_on, 'external_invoice_marked', label='External Invoice Marked',
                document_number=link.invoice_number,
                company=boe.company.name if (boe and boe.company) else None,
                quantity=link.qty, cif=link.cif_fc,
                user=user_label(link.created_by), status=link.status,
                remarks=link.notes or 'Marked as external/out-of-system invoice',
                entity_reference=f"external_invoice_link:{link.id}", event_source='ExternalInvoiceLink',
            )

        # ---- Manual adjustments / reconciliation actions (existing audit log) ----
        for log in ReconciliationLog.objects.filter(license_item__license=license_obj).select_related('user'):
            add(
                log.created_on,
                'manual_adjustment' if log.action == ReconciliationLog.ACTION_RECALCULATE else 'reconciliation_action',
                label=log.get_action_display(),
                document_number=None, company=None, quantity=None, cif=None,
                user=user_label(log.user), status=log.action,
                remarks=log.reason or '-',
                entity_reference=f"reconciliation_log:{log.id}", event_source='ReconciliationLog',
            )

        dated.sort(key=lambda pair: pair[0])
        events = []
        for i, (_, event) in enumerate(dated, start=1):
            event['sr'] = i
            events.append(event)
        return events

    # ------------------------------------------------------------------
    # Warnings
    # ------------------------------------------------------------------

    @staticmethod
    def build_warnings(license_obj, financial_summary, reconciliation_summary, invoice_boe, boe_allotment):
        """
        Each warning carries a STABLE identity (`warning_type`,
        `entity_type`, `entity_id`) — recomputed fresh every call, but
        deterministic, so it can be matched against a persisted
        `IgnoredWarning` row across requests. `ignored`/`ignored_by`/
        `ignored_at`/`reason` are populated from that model purely for
        display; ignoring a warning NEVER changes any value elsewhere in
        this dataset (financial_ledger/customs_ledger/reconciliation are
        computed before this method runs and are never re-touched here).
        """
        from apps.reconciliation.models import IgnoredWarning

        warnings = []

        def add(warning_type, entity_type, entity_id, message):
            warnings.append({
                'warning_type': warning_type, 'entity_type': entity_type, 'entity_id': str(entity_id),
                'message': message, 'ignored': False, 'ignored_by': None, 'ignored_at': None, 'reason': '',
            })

        # `financial_summary['mismatched']` and `reconciliation_summary
        # ['matched']` are now the SAME check (Financial Ledger's own
        # `computed_balance` vs the independently-recomputed `calculate_
        # financial_balance` — see `build_reconciliation_summary`'s
        # docstring: no more Customs-vs-Balance-Engine comparison, that gap
        # is deliberate and surfaced separately via `customs_ledger_
        # balance`/`previous_owner_utilisation`, never a warning). ONE
        # warning, not two, for what is now one underlying condition.
        if financial_summary['mismatched']:
            add(
                'FINANCIAL_MISMATCH', 'LICENSE', license_obj.id,
                f"Financial Ledger balance (${financial_summary['computed_balance']:,.2f}) differs from the "
                f"Balance Engine (${financial_summary['engine_balance']:,.2f}) by more than the "
                f"${financial_summary['tolerance']:,.2f} tolerance — a genuine calculation inconsistency, "
                "not the expected Financial-vs-Customs gap for a licence with hidden BOEs.",
            )
        for inv in invoice_boe:
            if inv['status'] == 'UNMATCHED':
                add(
                    'UNMATCHED_INVOICE', 'TRADE_LINE', inv['trade_line_id'],
                    f"Invoice {inv['invoice_number']} has no BOE linked yet.",
                )
        for boe in boe_allotment:
            if boe['status'] == 'UNSOURCED' and boe['remaining_cif'] > DEC_0:
                add(
                    'UNSOURCED_BOE', 'ROW_DETAILS', boe['row_details_id'],
                    f"BOE {boe['bill_of_entry_number']} has ${boe['remaining_cif']:,.2f} not sourced from any allotment.",
                )

        if warnings:
            ignored_map = {
                (row.warning_type, row.entity_type, row.entity_id): row
                for row in IgnoredWarning.objects.filter(license=license_obj)
            }
            for w in warnings:
                row = ignored_map.get((w['warning_type'], w['entity_type'], w['entity_id']))
                if row and row.ignored:
                    w['ignored'] = True
                    w['ignored_by'] = row.ignored_by.get_username() if row.ignored_by else None
                    w['ignored_at'] = row.ignored_at
                    w['reason'] = row.reason

        return warnings

    # ------------------------------------------------------------------
    # Top-level entrypoint
    # ------------------------------------------------------------------

    @classmethod
    def build(cls, license_obj, show_hidden=False):
        """Returns the full `LicenseLedgerData` dict — the single dataset
        the workspace UI, PDF, and Excel exporters all render from.

        `show_hidden` is threaded ONLY to `build_customs_ledger` (see its
        docstring) — the Financial Ledger and every other section always
        exclude hidden BOEs regardless of this flag; only the Customs
        Ledger's audit view can ever render them.

        Fetches the canonical TRADE dataset once; it supplies only the
        informational `trade_running_balance` (OD-10). The Current Balance is
        always the Balance Engine figure, never the canonical trade total.
        """
        from apps.license.services.canonical_ledger_service import CanonicalLedgerService

        alloc_map = boe_invoice_allocation_map(license_obj)
        ext_map = boe_external_invoice_map(license_obj)

        # Canonical trade dataset (informational trade-only total; see OD-10)
        try:
            canonical_data = CanonicalLedgerService.build_canonical_ledger_dataset(
                license_id=license_obj.id,
                license_type='DFIA'
            )
        except Exception:
            # Fallback if canonical service fails (shouldn't happen in normal operation)
            canonical_data = None

        financial_rows, financial_summary = cls.build_financial_ledger(
            license_obj, alloc_map, ext_map, canonical_data=canonical_data
        )
        customs_rows, customs_summary = cls.build_customs_ledger(
            license_obj, show_hidden=show_hidden, canonical_data=canonical_data
        )
        # `boe_allotment` is not exposed as a top-level response key (its
        # consuming UI section was removed) but `build_warnings()` still
        # needs it to compute the UNSOURCED_BOE warning below. `invoice_boe`
        # IS re-exposed, filtered to `pending_invoice_groups` below — see
        # the Licence Trade Group Rule in `build_invoice_boe_relationships`'
        # docstring: a group with `pending_boes == 0` is fully invoiced and
        # must disappear from the Pending Invoice workflow entirely, never
        # shown as an empty/zero-pending group.
        invoice_boe = cls.build_invoice_boe_relationships(license_obj)
        pending_invoice_groups = [group for group in invoice_boe if group['pending_boes'] > 0]
        boe_allotment = cls.build_boe_allotment_relationships(license_obj)
        reconciliation = cls.build_reconciliation_summary(license_obj, financial_summary, customs_summary)
        warnings = cls.build_warnings(license_obj, financial_summary, reconciliation, invoice_boe, boe_allotment)
        timeline = cls.build_timeline(license_obj)

        original_qty = sum(
            (item.quantity or DEC_0) for item in license_obj.import_license.all()
        ) or DEC_0
        current_qty = sum(
            (item.available_quantity or DEC_0) for item in license_obj.import_license.all()
        ) or DEC_0

        engine_balance = financial_summary['engine_balance']
        integrity_score = Decimal('100') if reconciliation['matched'] else max(
            Decimal('0'),
            Decimal('100') - (reconciliation['difference'] / max(engine_balance, Decimal('1')) * Decimal('100')),
        )

        return {
            'license': {
                'id': license_obj.id,
                'license_number': license_obj.license_number,
                'license_date': license_obj.license_date,
                'license_expiry_date': license_obj.license_expiry_date,
                'exporter': license_obj.exporter.name if license_obj.exporter else None,
                'original_cif': financial_summary['opening_balance'],
                'original_qty': original_qty,
                'current_balance_cif': engine_balance,
                'current_balance_qty': current_qty,
                'financial_integrity_score': integrity_score.quantize(Decimal('0.1')),
                'difference': reconciliation['difference'],
            },
            'financial_ledger': {'rows': financial_rows, 'summary': financial_summary},
            'customs_ledger': {'rows': customs_rows, 'summary': customs_summary},
            'reconciliation': reconciliation,
            # Licence Trade Group Rule (see `build_invoice_boe_
            # relationships`'s docstring): only groups with >=1 BOE still
            # pending invoice linkage — a fully-invoiced group is entirely
            # absent, never shown at zero. Purely a display/workflow
            # grouping; never affects any balance figure above.
            'pending_invoice_groups': pending_invoice_groups,
            'warnings': warnings,
            'timeline': timeline,
        }
