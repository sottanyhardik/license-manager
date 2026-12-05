# reconciliation/tests/test_reconciliation.py
"""
Tests for the BOE / Invoice Reconciliation panel (Phase 1):
- Detection queries (`services/queries.py`) against fixtures that
  reproduce the exact scenario each one is meant to catch.
- The `link` / `note` / `merge-boe` write actions (`views.py`), asserting
  both the underlying model state change AND that a `ReconciliationLog`
  row is created with the correct before/after.
"""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from rest_framework.test import APIClient

from apps.core.constants import DEBIT, DEC_0
from apps.core.models import CompanyModel, PortModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.trade.models import LicenseTrade, LicenseTradeLine

from apps.reconciliation.models import (
    ExternalInvoiceLink,
    InvoiceBOEAllocation,
    ReconciliationLog,
    ReconciliationNote,
)
from apps.reconciliation import selectors as reconciliation_queries
from apps.reconciliation.services.allocation_service import create_invoice_boe_allocation

User = get_user_model()


class ReconciliationFixtureMixin:
    """Shared model-creation helpers, mirroring
    apps/license/tests/test_balance_calculator.py's DB-backed fixtures."""

    def make_company(self, name="Test Co"):
        return CompanyModel.objects.create(iec=str(uuid.uuid4().int)[:10], name=name)

    def make_port(self):
        return PortModel.objects.create(code=str(uuid.uuid4().int)[:6], name="Test Port")

    def make_license(self, company):
        return LicenseDetailsModel.objects.create(
            license_number="03" + str(uuid.uuid4().int)[:8],
            license_date=datetime.now().date(),
            license_expiry_date=datetime.now().date() + timedelta(days=365),
            exporter=company,
        )

    def make_item(self, license_obj, serial_number):
        return LicenseImportItemsModel.objects.create(
            license=license_obj,
            serial_number=serial_number,
            description=f"Test Import Item {serial_number}",
            quantity=Decimal("1000.000"),
            available_quantity=Decimal("1000.000"),
        )

    def make_boe(self, company, port=None, number=None, boe_date=None, invoice_no=""):
        return BillOfEntryModel.objects.create(
            company=company,
            port=port,
            bill_of_entry_number=number or str(uuid.uuid4().int)[:9],
            bill_of_entry_date=boe_date or datetime.now().date(),
            exchange_rate=Decimal("84.50"),
            invoice_no=invoice_no,
        )

    def make_debit_row(self, boe, item, cif_fc, qty=Decimal("100.000")):
        return RowDetails.objects.create(
            bill_of_entry=boe,
            sr_number=item,
            transaction_type=DEBIT,
            cif_inr=cif_fc * Decimal("84.5"),
            cif_fc=cif_fc,
            qty=qty,
        )

    def make_sale_trade(self, company, boes=None, invoice_number=None):
        trade = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            invoice_number=invoice_number or f"INV-TEST-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
        )
        if boes:
            trade.boes.set(boes)
        return trade

    def make_trade_line(self, trade, item, cif_fc, qty_kg=Decimal("100.0000")):
        return LicenseTradeLine.objects.create(
            trade=trade,
            sr_number=item,
            description=item.description or "Test Item",
            mode=LicenseTradeLine.MODE_CIF_INR,
            cif_fc=cif_fc,
            cif_inr=cif_fc * Decimal("84.5"),
            qty_kg=qty_kg,
        )


# ---------------------------------------------------------------------------
# Detection queries
# ---------------------------------------------------------------------------

class MissingBoeQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_sale_line_with_no_boe_linked(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        trade = self.make_sale_trade(company, boes=None)
        self.make_trade_line(trade, item, cif_fc=Decimal("500.00"))

        rows = reconciliation_queries.missing_boe()

        matching = [r for r in rows if r["trade_id"] == trade.id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["cif_fc"], Decimal("500.00"))
        self.assertEqual(matching[0]["license_number"], license_obj.license_number)

    def test_excludes_sale_line_when_boe_is_linked(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        trade = self.make_sale_trade(company, boes=[boe])
        self.make_trade_line(trade, item, cif_fc=Decimal("500.00"))

        rows = reconciliation_queries.missing_boe()

        self.assertFalse(any(r["trade_id"] == trade.id for r in rows))

    def test_excludes_purchase_direction(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        trade = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_PURCHASE,
            to_company=company,
            invoice_number=f"P-TEST-{uuid.uuid4().int % 999999:06d}",
        )
        self.make_trade_line(trade, item, cif_fc=Decimal("500.00"))

        rows = reconciliation_queries.missing_boe()

        self.assertFalse(any(r["trade_id"] == trade.id for r in rows))


class MissingInvoiceQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_boe_with_blank_invoice_no(self):
        company = self.make_company()
        boe = self.make_boe(company, invoice_no="")

        rows = reconciliation_queries.missing_invoice()

        self.assertTrue(any(r["boe_id"] == boe.id for r in rows))

    def test_excludes_boe_with_invoice_no_set(self):
        company = self.make_company()
        boe = self.make_boe(company, invoice_no="SOME/INV/0001")

        rows = reconciliation_queries.missing_invoice()

        self.assertFalse(any(r["boe_id"] == boe.id for r in rows))


class DuplicateDebitsQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_the_double_debit_bug_scenario(self):
        """SALE line debits sr_number, a RowDetails debit row ALSO debits
        the same sr_number on a BOE NOT in that trade's boes -> flagged."""
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        self.make_debit_row(boe, item, cif_fc=Decimal("1000.00"))
        trade = self.make_sale_trade(company, boes=None)  # NOT linked
        self.make_trade_line(trade, item, cif_fc=Decimal("1000.00"))

        rows = reconciliation_queries.duplicate_debits()

        matching = [r for r in rows if r["trade_id"] == trade.id and r["boe_id"] == boe.id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["invoice_debit"], Decimal("1000.00"))
        self.assertEqual(matching[0]["boe_debit"], Decimal("1000.00"))
        self.assertEqual(matching[0]["difference"], Decimal("0.00"))

    def test_line_level_fix_excludes_matched_boe(self):
        """When an ACTIVE InvoiceBOEAllocation ties the trade line to the
        BOE debit row, it's excluded by calculate_debit()'s allocation-
        driven exclusion -- must NOT show up as a duplicate here either.

        Phase A: merely linking the BOE to the trade's `boes` M2M is no
        longer sufficient on its own for calculate_debit() to exclude a
        row -- an explicit, ACTIVE InvoiceBOEAllocation is required, and
        duplicate_debits()'s "already excluded" check mirrors that same
        condition (see queries.duplicate_debits()'s docstring).
        """
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        debit_row = self.make_debit_row(boe, item, cif_fc=Decimal("1000.00"))
        trade = self.make_sale_trade(company, boes=[boe])  # linked
        trade_line = self.make_trade_line(trade, item, cif_fc=Decimal("1000.00"))
        create_invoice_boe_allocation(
            trade_line=trade_line,
            row_details=debit_row,
            qty=DEC_0,
            cif_fc=Decimal("1000.00"),
            cif_inr=Decimal("1000.00") * Decimal("84.5"),
            user=None,
        )

        rows = reconciliation_queries.duplicate_debits()

        self.assertFalse(any(r["trade_id"] == trade.id for r in rows))


class DuplicateSourceQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_duplicate_sale_invoice_source_reference(self):
        company = self.make_company()
        buyer = self.make_company("Buyer Co")
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        source_reference = f"SRC-DUP-{uuid.uuid4().int % 999999:06d}"
        trade_a = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-DUP-A-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
            source_document_number=source_reference,
        )
        trade_b = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-DUP-B-{uuid.uuid4().int % 999999:06d}",
            invoice_date=trade_a.invoice_date,
            source_document_number=source_reference,
        )
        self.make_trade_line(trade_a, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        self.make_trade_line(trade_b, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))

        rows = reconciliation_queries.duplicate_sources()

        matching = [row for row in rows if row["duplicate_type"] == "DUPLICATE_TRADE_SOURCE_REFERENCE" and source_reference in row["source_reference"]]
        self.assertEqual(len(matching), 1)
        self.assertEqual(set(matching[0]["source_ids"]), {trade_a.id, trade_b.id})
        self.assertEqual(matching[0]["canonical_source_id"], trade_a.id)
        self.assertIn("source_document_number", matching[0]["evidence"])

    def test_similar_sales_with_distinct_invoice_references_are_not_duplicate_sources(self):
        company = self.make_company()
        buyer = self.make_company("Buyer Co")
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        trade_a = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-A-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
        )
        trade_b = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-B-{uuid.uuid4().int % 999999:06d}",
            invoice_date=trade_a.invoice_date,
        )
        self.make_trade_line(trade_a, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        self.make_trade_line(trade_b, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))

        rows = reconciliation_queries.duplicate_sources()

        duplicate_trade_ids = {source_id for row in rows for source_id in row.get("source_ids", [])}
        self.assertNotIn(trade_a.id, duplicate_trade_ids)
        self.assertNotIn(trade_b.id, duplicate_trade_ids)


    def test_same_source_document_number_for_different_parties_is_not_duplicate(self):
        company_a = self.make_company("Seller A")
        company_b = self.make_company("Seller B")
        buyer_a = self.make_company("Buyer A")
        buyer_b = self.make_company("Buyer B")
        source_reference = f"SRC-SHARED-{uuid.uuid4().int % 999999:06d}"
        trade_a = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company_a,
            to_company=buyer_a,
            invoice_number=f"INV-SHARED-A-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
            source_document_number=source_reference,
        )
        trade_b = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company_b,
            to_company=buyer_b,
            invoice_number=f"INV-SHARED-B-{uuid.uuid4().int % 999999:06d}",
            invoice_date=trade_a.invoice_date,
            source_document_number=source_reference,
        )

        rows = reconciliation_queries.duplicate_sources()

        duplicate_trade_ids = {source_id for row in rows for source_id in row.get("source_ids", [])}
        self.assertNotIn(trade_a.id, duplicate_trade_ids)
        self.assertNotIn(trade_b.id, duplicate_trade_ids)

    def test_detects_duplicate_sale_source_line_identity(self):
        company = self.make_company()
        buyer = self.make_company("Buyer Co")
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        source_line_uuid = uuid.uuid4()
        trade_a = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-LINE-A-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
        )
        trade_b = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-LINE-B-{uuid.uuid4().int % 999999:06d}",
            invoice_date=trade_a.invoice_date,
        )
        line_a = self.make_trade_line(trade_a, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        line_b = self.make_trade_line(trade_b, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        LicenseTradeLine.objects.filter(pk__in=[line_a.pk, line_b.pk]).update(transaction_pair_uuid=source_line_uuid)

        rows = reconciliation_queries.duplicate_sources()

        matching = [row for row in rows if row["duplicate_type"] == "DUPLICATE_TRADE_SOURCE_LINE" and str(source_line_uuid) in row["source_reference"]]
        self.assertEqual(len(matching), 1)
        self.assertEqual(set(matching[0]["source_ids"]), {line_a.id, line_b.id})
        self.assertEqual(matching[0]["canonical_source_id"], line_a.id)
        self.assertIn("transaction_pair_uuid", matching[0]["evidence"])

    def test_legitimate_sale_purchase_counterpart_lines_are_not_duplicate_source_lines(self):
        company = self.make_company()
        buyer = self.make_company("Buyer Co")
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        source_line_uuid = uuid.uuid4()
        sale = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-LINE-SALE-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
        )
        purchase = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_PURCHASE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-LINE-PURCHASE-{uuid.uuid4().int % 999999:06d}",
            invoice_date=sale.invoice_date,
        )
        sale_line = self.make_trade_line(sale, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        purchase_line = self.make_trade_line(purchase, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        sale_line.counterpart_line = purchase_line
        sale_line.transaction_pair_uuid = source_line_uuid
        sale_line.save(update_fields=["counterpart_line", "transaction_pair_uuid"])
        purchase_line.counterpart_line = sale_line
        purchase_line.transaction_pair_uuid = source_line_uuid
        purchase_line.save(update_fields=["counterpart_line", "transaction_pair_uuid"])

        rows = reconciliation_queries.duplicate_sources()

        matching = [row for row in rows if row["duplicate_type"] == "DUPLICATE_TRADE_SOURCE_LINE" and str(source_line_uuid) in row["source_reference"]]
        self.assertEqual(matching, [])

    def test_detects_duplicate_active_formal_invoice_boe_allocation_rows(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        row = self.make_debit_row(boe, item, cif_fc=Decimal("100.00"), qty=Decimal("10.000"))
        trade = self.make_sale_trade(company)
        line = self.make_trade_line(trade, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        first = InvoiceBOEAllocation.objects.create(
            trade_line=line,
            row_details=row,
            allocated_qty=Decimal("10.0000"),
            allocated_cif_fc=Decimal("100.000"),
            allocated_cif_inr=Decimal("8450.000"),
            status=InvoiceBOEAllocation.STATUS_ACTIVE,
            is_current=True,
        )
        second = InvoiceBOEAllocation.objects.create(
            trade_line=line,
            row_details=row,
            allocated_qty=Decimal("10.0000"),
            allocated_cif_fc=Decimal("100.000"),
            allocated_cif_inr=Decimal("8450.000"),
            status=InvoiceBOEAllocation.STATUS_ACTIVE,
            is_current=True,
        )

        rows = reconciliation_queries.duplicate_sources()

        matching = [row for row in rows if row["duplicate_type"] == "DUPLICATE_FORMAL_INVOICE_BOE_ALLOCATION"]
        self.assertEqual(len(matching), 1)
        self.assertEqual(set(matching[0]["source_ids"]), {first.id, second.id})
        self.assertEqual(matching[0]["canonical_source_id"], first.id)
        self.assertIn("trade_line_id", matching[0]["evidence"])

    def test_duplicate_sources_api_and_summary_expose_count(self):
        company = self.make_company()
        buyer = self.make_company("Buyer Co")
        source_reference = f"SRC-DUP-API-{uuid.uuid4().int % 999999:06d}"
        LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-DUP-API-A-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
            source_document_number=source_reference,
        )
        LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE,
            from_company=company,
            to_company=buyer,
            invoice_number=f"INV-DUP-API-B-{uuid.uuid4().int % 999999:06d}",
            invoice_date=datetime.now().date(),
            source_document_number=source_reference,
        )
        user = User.objects.create_user(username="recon-duplicate-source-api", is_superuser=True)
        client = APIClient()
        client.force_authenticate(user)

        detail = client.get(reverse("reconciliation:reconciliation-duplicate-sources"))
        summary = client.get(reverse("reconciliation:reconciliation-summary"))

        self.assertEqual(detail.status_code, 200, detail.json())
        rows = detail.json().get("results", detail.json())
        self.assertTrue(any(row["duplicate_type"] == "DUPLICATE_TRADE_SOURCE_REFERENCE" for row in rows))
        self.assertEqual(summary.status_code, 200, summary.json())
        self.assertGreaterEqual(summary.json()["duplicate_sources"], 1)


class MissingDirectSaleSourceQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_import_item_with_missing_direct_sale_source_coverage(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.available_quantity = Decimal("90.000")
        item.cif_fc = Decimal("1000.00")
        item.available_value = Decimal("900.00")
        item.save(update_fields=["quantity", "available_quantity", "cif_fc", "available_value"])

        rows = reconciliation_queries.missing_direct_sale_source()

        matching = [row for row in rows if row["import_item_id"] == item.id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["exception_type"], "MISSING_DIRECT_SALE_SOURCE")
        self.assertEqual(matching[0]["direct_sale_source_status"], "INCOMPLETE")
        self.assertEqual(matching[0]["license_number"], license_obj.license_number)
        self.assertEqual(matching[0]["stored_available_quantity"], Decimal("90.000"))
        self.assertEqual(matching[0]["canonical_available_quantity"], Decimal("100.000"))

    def test_excludes_verified_zero_direct_sale_source_items(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)

        rows = reconciliation_queries.missing_direct_sale_source()

        self.assertFalse(any(row["import_item_id"] == item.id for row in rows))

    def test_missing_direct_sale_source_api_and_summary_expose_count(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.available_quantity = Decimal("90.000")
        item.cif_fc = Decimal("1000.00")
        item.available_value = Decimal("900.00")
        item.save(update_fields=["quantity", "available_quantity", "cif_fc", "available_value"])
        user = User.objects.create_user(username="recon-missing-direct-sale-api", is_superuser=True)
        client = APIClient()
        client.force_authenticate(user)

        detail = client.get(reverse("reconciliation:reconciliation-missing-direct-sale-source"))
        summary = client.get(reverse("reconciliation:reconciliation-summary"))

        self.assertEqual(detail.status_code, 200, detail.json())
        rows = detail.json().get("results", detail.json())
        self.assertTrue(any(row["import_item_id"] == item.id for row in rows))
        self.assertEqual(summary.status_code, 200, summary.json())
        self.assertGreaterEqual(summary.json()["missing_direct_sale_source"], 1)


class StaleCachedBalanceReconciliationTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_stale_cached_available_quantity_with_formula_components(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.debited_quantity = Decimal("10.000")
        item.allotted_quantity = Decimal("5.000")
        item.available_quantity = Decimal("90.000")
        item.cif_fc = Decimal("1000.00")
        item.debited_value = Decimal("100.00")
        item.allotted_value = Decimal("50.00")
        item.available_value = Decimal("900.00")
        item.save(update_fields=[
            "quantity", "debited_quantity", "allotted_quantity", "available_quantity",
            "cif_fc", "debited_value", "allotted_value", "available_value",
        ])

        rows = reconciliation_queries.stale_cached_balances()

        matching = [row for row in rows if row["import_item_id"] == item.id]
        self.assertEqual(len(matching), 1)
        row = matching[0]
        self.assertEqual(row["exception_type"], "STALE_CACHED_BALANCE")
        self.assertEqual(row["stored_available_quantity"], Decimal("90.000"))
        self.assertEqual(row["canonical_available_quantity"], Decimal("85.000"))
        self.assertEqual(row["original_quantity"], Decimal("100.000"))
        self.assertEqual(row["verified_debited_quantity"], Decimal("10.000"))
        self.assertEqual(row["outstanding_allotted_quantity"], Decimal("5.000"))
        self.assertEqual(row["verified_direct_sale_quantity"], Decimal("0.000"))
        self.assertEqual(row["source_completeness"], "INCOMPLETE")
        self.assertIn("stored_available_quantity", row["discrepancies"])
        self.assertIn("No direct-sale source rows prove whether the stale cache is direct-sale consumption or a cache error.", row["warnings"])

    def test_excludes_items_whose_cached_available_quantity_matches_canonical_formula(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.debited_quantity = Decimal("10.000")
        item.allotted_quantity = Decimal("5.000")
        item.available_quantity = Decimal("85.000")
        item.cif_fc = Decimal("1000.00")
        item.debited_value = Decimal("100.00")
        item.allotted_value = Decimal("50.00")
        item.available_value = Decimal("850.00")
        item.save(update_fields=[
            "quantity", "debited_quantity", "allotted_quantity", "available_quantity",
            "cif_fc", "debited_value", "allotted_value", "available_value",
        ])

        rows = reconciliation_queries.stale_cached_balances()

        self.assertFalse(any(row["import_item_id"] == item.id for row in rows))

    def test_stale_cached_balance_api_and_summary_expose_count(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.debited_quantity = Decimal("10.000")
        item.available_quantity = Decimal("99.000")
        item.cif_fc = Decimal("1000.00")
        item.debited_value = Decimal("100.00")
        item.available_value = Decimal("999.00")
        item.save(update_fields=["quantity", "debited_quantity", "available_quantity", "cif_fc", "debited_value", "available_value"])
        user = User.objects.create_user(username="recon-stale-api", is_superuser=True)
        client = APIClient()
        client.force_authenticate(user)

        detail = client.get(reverse("reconciliation:reconciliation-stale-cached-balances"))
        summary = client.get(reverse("reconciliation:reconciliation-summary"))

        self.assertEqual(detail.status_code, 200, detail.json())
        rows = detail.json().get("results", detail.json())
        self.assertTrue(any(row["import_item_id"] == item.id for row in rows))
        self.assertEqual(summary.status_code, 200, summary.json())
        self.assertGreaterEqual(summary.json()["stale_cached_balances"], 1)

    def test_recalculate_cached_balance_dry_run_does_not_mutate_or_log(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.debited_quantity = Decimal("10.000")
        item.available_quantity = Decimal("99.000")
        item.cif_fc = Decimal("1000.00")
        item.debited_value = Decimal("100.00")
        item.available_value = Decimal("999.00")
        item.save(update_fields=["quantity", "debited_quantity", "available_quantity", "cif_fc", "debited_value", "available_value"])
        user = User.objects.create_user(username="recon-stale-dry-run", is_superuser=True)
        client = APIClient()
        client.force_authenticate(user)

        response = client.post(reverse("reconciliation:reconciliation-reconcile-cached-balance"), {"import_item_id": item.id, "dry_run": True}, format="json")

        self.assertEqual(response.status_code, 200, response.json())
        item.refresh_from_db()
        self.assertEqual(item.available_quantity, Decimal("99.000"))
        self.assertFalse(ReconciliationLog.objects.filter(license_item=item, action=ReconciliationLog.ACTION_RECALCULATE).exists())
        self.assertTrue(response.json()["dry_run"])
        self.assertEqual(Decimal(response.json()["after"]["available_quantity"]), Decimal("90.000"))

    def test_recalculate_cached_balance_rejects_apply_when_direct_sale_source_incomplete(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        item.quantity = Decimal("100.000")
        item.debited_quantity = Decimal("10.000")
        item.available_quantity = Decimal("99.000")
        item.cif_fc = Decimal("1000.00")
        item.debited_value = Decimal("100.00")
        item.available_value = Decimal("999.00")
        item.save(update_fields=["quantity", "debited_quantity", "available_quantity", "cif_fc", "debited_value", "available_value"])
        user = User.objects.create_user(username="recon-stale-apply-incomplete", is_superuser=True)
        client = APIClient()
        client.force_authenticate(user)

        response = client.post(reverse("reconciliation:reconciliation-reconcile-cached-balance"), {"import_item_id": item.id, "dry_run": False, "reason": "operator reconciliation"}, format="json")

        self.assertEqual(response.status_code, 409, response.json())
        item.refresh_from_db()
        self.assertEqual(item.available_quantity, Decimal("99.000"))
        self.assertFalse(ReconciliationLog.objects.filter(license_item=item, action=ReconciliationLog.ACTION_RECALCULATE).exists())

    def test_recalculate_cached_balance_rejects_invalid_import_item_id(self):
        client = APIClient()
        client.force_authenticate(User.objects.create_user(username="recon-invalid-item", is_superuser=True))

        response = client.post(
            reverse("reconciliation:reconciliation-reconcile-cached-balance"),
            {"import_item_id": "invalid", "dry_run": False},
            format="json",
        )

        self.assertEqual(response.status_code, 400, response.json())
        self.assertIn("import_item_id", response.json())

    def test_recalculate_cached_balance_apply_requires_license_manager_role(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        trade = self.make_sale_trade(company)
        self.make_trade_line(trade, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        LicenseImportItemsModel.objects.filter(pk=item.pk).update(
            quantity=Decimal("100.000"),
            available_quantity=Decimal("99.000"),
            cif_fc=Decimal("1000.00"),
            available_value=Decimal("999.00"),
        )
        item.refresh_from_db()
        user = User.objects.create_user(username="recon-stale-no-license")
        user.groups.add(Group.objects.get_or_create(name="TRADE_MANAGER")[0], Group.objects.get_or_create(name="BOE_MANAGER")[0])
        client = APIClient()
        client.force_authenticate(user)

        response = client.post(reverse("reconciliation:reconciliation-reconcile-cached-balance"), {"import_item_id": item.id, "dry_run": False}, format="json")

        self.assertEqual(response.status_code, 403, response.json())
        item.refresh_from_db()
        self.assertEqual(item.available_quantity, Decimal("99.000"))

    def test_recalculate_cached_balance_updates_complete_source_cache_with_audit_log(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        trade = self.make_sale_trade(company)
        self.make_trade_line(trade, item, cif_fc=Decimal("100.00"), qty_kg=Decimal("10.0000"))
        LicenseImportItemsModel.objects.filter(pk=item.pk).update(
            quantity=Decimal("100.000"),
            available_quantity=Decimal("99.000"),
            cif_fc=Decimal("1000.00"),
            available_value=Decimal("999.00"),
        )
        item.refresh_from_db()
        user = User.objects.create_user(username="recon-stale-apply", is_superuser=True)
        client = APIClient()
        client.force_authenticate(user)

        response = client.post(reverse("reconciliation:reconciliation-reconcile-cached-balance"), {"import_item_id": item.id, "dry_run": False, "reason": "operator reconciliation"}, format="json")

        self.assertEqual(response.status_code, 200, response.json())
        item.refresh_from_db()
        self.assertEqual(item.available_quantity, Decimal("90.000"))
        self.assertEqual(item.available_value, Decimal("900.00"))
        log = ReconciliationLog.objects.get(license_item=item, action=ReconciliationLog.ACTION_RECALCULATE)
        self.assertEqual(log.reason, "operator reconciliation")
        self.assertEqual(log.before["available_quantity"], "99.000")
        self.assertEqual(log.after["available_quantity"], "90.000")


class CifComparisonQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_flags_mismatch_beyond_tolerance(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        self.make_debit_row(boe, item, cif_fc=Decimal("1000.00"))
        trade = self.make_sale_trade(company, boes=[boe])
        # Invoice line total (1200) vs BOE debit total (1000) -- 200 diff,
        # comfortably beyond the default 1.00 tolerance.
        self.make_trade_line(trade, item, cif_fc=Decimal("1200.00"))

        rows = reconciliation_queries.cif_comparison()

        matching = [r for r in rows if r["trade_id"] == trade.id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["invoice_total"], Decimal("1200.00"))
        self.assertEqual(matching[0]["boe_total"], Decimal("1000.00"))
        self.assertEqual(matching[0]["difference"], Decimal("200.00"))

    def test_no_flag_when_within_tolerance(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        self.make_debit_row(boe, item, cif_fc=Decimal("1000.00"))
        trade = self.make_sale_trade(company, boes=[boe])
        self.make_trade_line(trade, item, cif_fc=Decimal("1000.00"))

        rows = reconciliation_queries.cif_comparison()

        self.assertFalse(any(r["trade_id"] == trade.id for r in rows))


class QtyComparisonQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_formal_invoice_boe_allocation_reports_greater_valid_quantity_evidence(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company)
        row = self.make_debit_row(boe, item, cif_fc=Decimal("300.00"), qty=Decimal("100.000"))
        trade = self.make_sale_trade(company)
        trade_line = self.make_trade_line(
            trade,
            item,
            cif_fc=Decimal("300.00"),
            qty_kg=Decimal("30.0000"),
        )
        create_invoice_boe_allocation(
            trade_line=trade_line,
            row_details=row,
            qty=Decimal("30.0000"),
            cif_fc=Decimal("300.00"),
            cif_inr=Decimal("300.00") * Decimal("84.5"),
            user=None,
        )

        rows = reconciliation_queries.qty_comparison()

        matching = [r for r in rows if r["trade_id"] == trade.id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["invoice_total"], Decimal("30.0000"))
        self.assertEqual(matching[0]["boe_total"], Decimal("100.000"))
        self.assertEqual(matching[0]["consumption_total"], Decimal("100.000"))
        self.assertEqual(matching[0]["quantity_source"], "BOE_GREATER_THAN_INVOICE")
        self.assertTrue(matching[0]["quantity_mismatch"])
        trade_line.refresh_from_db()
        row.refresh_from_db()
        self.assertEqual(trade_line.qty_kg, Decimal("30.0000"))
        self.assertEqual(row.qty, Decimal("100.000"))

    def test_formal_quantity_rows_do_not_hide_unrelated_legacy_quantity_mismatches(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        formal_item = self.make_item(license_obj, 1)
        formal_boe = self.make_boe(company)
        formal_row = self.make_debit_row(formal_boe, formal_item, cif_fc=Decimal("300.00"), qty=Decimal("100.000"))
        formal_trade = self.make_sale_trade(company)
        formal_line = self.make_trade_line(
            formal_trade, formal_item, cif_fc=Decimal("300.00"), qty_kg=Decimal("30.0000"),
        )
        create_invoice_boe_allocation(
            trade_line=formal_line,
            row_details=formal_row,
            qty=Decimal("30.0000"),
            cif_fc=Decimal("300.00"),
            cif_inr=Decimal("300.00") * Decimal("84.5"),
            user=None,
        )
        legacy_item = self.make_item(license_obj, 2)
        legacy_boe = self.make_boe(company)
        self.make_debit_row(legacy_boe, legacy_item, cif_fc=Decimal("200.00"), qty=Decimal("80.000"))
        legacy_trade = self.make_sale_trade(company, boes=[legacy_boe])
        self.make_trade_line(legacy_trade, legacy_item, cif_fc=Decimal("200.00"), qty_kg=Decimal("50.0000"))

        rows = reconciliation_queries.qty_comparison()

        self.assertTrue(any(r["trade_id"] == formal_trade.id for r in rows))
        legacy_match = [r for r in rows if r["trade_id"] == legacy_trade.id]
        self.assertEqual(len(legacy_match), 1)
        self.assertEqual(legacy_match[0]["consumption_total"], Decimal("80.000"))
        self.assertEqual(legacy_match[0]["quantity_source"], "BOE_GREATER_THAN_INVOICE")


class MultiBoeMultiInvoiceQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_multi_boe_per_invoice_detects_trade_with_two_boes(self):
        company = self.make_company()
        boe_a = self.make_boe(company)
        boe_b = self.make_boe(company)
        trade = self.make_sale_trade(company, boes=[boe_a, boe_b])

        rows = reconciliation_queries.multi_boe_per_invoice()

        matching = [r for r in rows if r["trade_id"] == trade.id]
        self.assertEqual(len(matching), 1)
        self.assertCountEqual(
            matching[0]["boe_numbers"],
            [boe_a.bill_of_entry_number, boe_b.bill_of_entry_number],
        )

    def test_multi_invoice_per_boe_detects_boe_with_two_trades(self):
        company = self.make_company()
        boe = self.make_boe(company)
        trade_a = self.make_sale_trade(company, boes=[boe])
        trade_b = self.make_sale_trade(company, boes=[boe])

        rows = reconciliation_queries.multi_invoice_per_boe()

        matching = [r for r in rows if r["boe_id"] == boe.id]
        self.assertEqual(len(matching), 1)
        self.assertCountEqual(
            matching[0]["invoice_numbers"],
            [trade_a.invoice_number, trade_b.invoice_number],
        )


class DuplicateBoesQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_detects_near_duplicate_boes(self):
        company = self.make_company()
        port = self.make_port()
        same_date = datetime.now().date()
        boe_a = self.make_boe(company, port=port, boe_date=same_date)
        boe_b = self.make_boe(company, port=port, boe_date=same_date)
        item_license = self.make_license(company)
        item_a = self.make_item(item_license, 1)
        item_b = self.make_item(item_license, 2)
        # Near-identical CIF (within default 1.00 tolerance).
        self.make_debit_row(boe_a, item_a, cif_fc=Decimal("1000.00"))
        self.make_debit_row(boe_b, item_b, cif_fc=Decimal("1000.50"))

        rows = reconciliation_queries.duplicate_boes()

        pair_ids = {(r["boe_id_a"], r["boe_id_b"]) for r in rows} | {
            (r["boe_id_b"], r["boe_id_a"]) for r in rows
        }
        self.assertIn((boe_a.id, boe_b.id), pair_ids)

    def test_no_flag_when_cif_far_apart(self):
        company = self.make_company()
        port = self.make_port()
        same_date = datetime.now().date()
        boe_a = self.make_boe(company, port=port, boe_date=same_date)
        boe_b = self.make_boe(company, port=port, boe_date=same_date)
        item_license = self.make_license(company)
        item_a = self.make_item(item_license, 1)
        item_b = self.make_item(item_license, 2)
        self.make_debit_row(boe_a, item_a, cif_fc=Decimal("1000.00"))
        self.make_debit_row(boe_b, item_b, cif_fc=Decimal("5000.00"))

        rows = reconciliation_queries.duplicate_boes()

        pair_ids = {(r["boe_id_a"], r["boe_id_b"]) for r in rows} | {
            (r["boe_id_b"], r["boe_id_a"]) for r in rows
        }
        self.assertNotIn((boe_a.id, boe_b.id), pair_ids)


class SummaryQueryTests(ReconciliationFixtureMixin, TestCase):
    def test_summary_returns_expected_keys(self):
        result = reconciliation_queries.summary()
        expected_keys = {
            "total_boe", "total_import_invoices", "matched", "unmatched_boe",
            "unmatched_invoice", "duplicate_debits", "missing_direct_sale_source",
            "duplicate_sources", "stale_cached_balances", "cif_difference",
        }
        self.assertEqual(set(result.keys()), expected_keys)


# ---------------------------------------------------------------------------
# Write actions
# ---------------------------------------------------------------------------

class ReconciliationWriteActionTests(ReconciliationFixtureMixin, TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username=f"reconciler-{uuid.uuid4().hex[:8]}",
            email=f"{uuid.uuid4().hex[:8]}@example.com",
            password="testpass123!",
            is_superuser=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_link_adds_boe_to_trade_and_logs(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        boe = self.make_boe(company, invoice_no="")
        trade = self.make_sale_trade(company, boes=None, invoice_number="LM/2025-26/0001")
        self.make_trade_line(trade, item, cif_fc=Decimal("500.00"))

        url = reverse("reconciliation:reconciliation-link")
        response = self.client.post(url, {"trade_id": trade.id, "boe_id": boe.id}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        trade.refresh_from_db()
        boe.refresh_from_db()
        self.assertIn(boe.id, trade.boes.values_list("id", flat=True))
        # Shared stamping helper should have copied the trade's invoice onto the BOE.
        self.assertEqual(boe.invoice_no, "LM/2025-26/0001")

        log = ReconciliationLog.objects.filter(action=ReconciliationLog.ACTION_LINK, trade=trade).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.bill_of_entry_id, boe.id)
        self.assertEqual(log.before["boe_ids"], [])
        self.assertEqual(log.after["boe_ids"], [boe.id])
        self.assertEqual(log.user_id, self.user.id)

    def test_link_does_not_unhide_a_genuinely_hidden_boe(self):
        """Linking a genuinely-hidden BOE to an unrelated trade for invoicing,
        exercised through the real HTTP endpoint (POST /reconciliation/link/).
        Uses its own company/license/BOE/date range, independent of any
        other test, to confirm the guard is general and not special-cased
        to a single license."""
        from apps.bill_of_entry.services.boe_service import hide_boe
        from apps.bill_of_entry.models import genuinely_hidden_boe_ids
        from apps.license.services.balance_calculator import LicenseBalanceCalculator

        company = self.make_company("Link Endpoint Hidden Co")
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        from apps.license.models import LicenseExportItemModel
        LicenseExportItemModel.objects.create(license=license_obj, cif_fc=Decimal("80000.00"))

        boe = self.make_boe(company, invoice_no="LGL/2026-27/0080",
                            boe_date=datetime(2025, 3, 1).date())
        self.make_debit_row(boe, item, cif_fc=Decimal("6000.00"), qty=Decimal("60.000"))

        hide_result = hide_boe(boe, user=None, reason="Previous owner utilisation")
        self.assertTrue(hide_result["is_hidden"])
        boe.refresh_from_db()
        self.assertEqual(boe.invoice_no, "OTH")

        license_obj.refresh_from_db()
        balance_before = LicenseBalanceCalculator.calculate_financial_balance(license_obj)

        # An unrelated Sale trade, own invoice number, own (later) invoice date.
        trade = self.make_sale_trade(company, boes=None, invoice_number="PUR/2026-27/0088")

        url = reverse("reconciliation:reconciliation-link")
        response = self.client.post(url, {"trade_id": trade.id, "boe_id": boe.id}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        trade.refresh_from_db()
        boe.refresh_from_db()
        self.assertIn(boe.id, trade.boes.values_list("id", flat=True),
                      "the link itself (trade.boes.add) must still succeed")
        self.assertEqual(boe.invoice_no, "OTH",
                          "hidden BOE's invoice_no must not be overwritten by the link action")
        self.assertIn(boe.id, genuinely_hidden_boe_ids(boe_ids=[boe.id]))

        license_obj.refresh_from_db()
        balance_after = LicenseBalanceCalculator.calculate_financial_balance(license_obj)
        self.assertEqual(balance_after, balance_before,
                          "live balance must not move when linking a hidden BOE for invoicing")

    def test_note_creates_reconciliation_note_and_log(self):
        company = self.make_company()
        trade = self.make_sale_trade(company, boes=None)

        url = reverse("reconciliation:reconciliation-note")
        response = self.client.post(
            url,
            {"status": "IGNORED", "reason": "Known bulk-import artifact", "trade_id": trade.id},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        note = ReconciliationNote.objects.get(trade=trade)
        self.assertEqual(note.status, ReconciliationNote.STATUS_IGNORED)
        self.assertEqual(note.reason, "Known bulk-import artifact")

        log = ReconciliationLog.objects.filter(action=ReconciliationLog.ACTION_IGNORE, trade=trade).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.after["status"], "IGNORED")

    def test_note_rejects_multiple_targets(self):
        company = self.make_company()
        trade = self.make_sale_trade(company, boes=None)
        boe = self.make_boe(company)

        url = reverse("reconciliation:reconciliation-note")
        response = self.client.post(
            url,
            {"status": "IGNORED", "trade_id": trade.id, "bill_of_entry_id": boe.id},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_merge_boe_rejects_non_integer_ids_with_400(self):
        company = self.make_company()
        target_boe = self.make_boe(company)
        url = reverse("reconciliation:reconciliation-merge-boe")
        for payload in (
            {"target_boe_id": target_boe.id, "source_boe_id": "abc"},
            {"target_boe_id": "x1", "source_boe_id": target_boe.id},
        ):
            response = self.client.post(url, payload, format="json")
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn("detail", response.data)
        self.assertTrue(BillOfEntryModel.objects.filter(id=target_boe.id).exists())

    def test_merge_boe_delegates_to_boe_service_and_logs(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        target_boe = self.make_boe(company)
        source_boe = self.make_boe(company)
        self.make_debit_row(source_boe, item, cif_fc=Decimal("750.00"))
        source_boe_id = source_boe.id

        url = reverse("reconciliation:reconciliation-merge-boe")
        response = self.client.post(
            url,
            {"target_boe_id": target_boe.id, "source_boe_id": source_boe_id},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(BillOfEntryModel.objects.filter(id=source_boe_id).exists())
        self.assertTrue(
            RowDetails.objects.filter(bill_of_entry=target_boe, sr_number=item).exists()
        )

        log = ReconciliationLog.objects.filter(
            action=ReconciliationLog.ACTION_MERGE_BOE, bill_of_entry=target_boe
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.before["source_boe_id"], source_boe_id)

    def test_merge_rejects_protected_duplicate_before_any_rows_move(self):
        """A protected skipped duplicate must reject the whole merge atomically."""
        company = self.make_company()
        license_obj = self.make_license(company)
        duplicate_item = self.make_item(license_obj, 1)
        movable_item = self.make_item(license_obj, 2)
        target_boe = self.make_boe(company)
        source_boe = self.make_boe(company)
        self.make_debit_row(target_boe, duplicate_item, cif_fc=Decimal("100.00"))
        protected_row = self.make_debit_row(source_boe, duplicate_item, cif_fc=Decimal("100.00"))
        movable_row = self.make_debit_row(source_boe, movable_item, cif_fc=Decimal("200.00"))
        trade = self.make_sale_trade(company)
        trade_line = self.make_trade_line(trade, duplicate_item, cif_fc=Decimal("100.00"))
        allocation = create_invoice_boe_allocation(
            trade_line, protected_row, qty=DEC_0, cif_fc=Decimal("100.00"),
            cif_inr=Decimal("8450.00"), user=self.user,
        )

        url = reverse("reconciliation:reconciliation-merge-boe")
        response = self.client.post(
            url, {"target_boe_id": target_boe.id, "source_boe_id": source_boe.id}, format="json"
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn(str(protected_row.id), response.data["detail"])
        self.assertTrue(BillOfEntryModel.objects.filter(id=source_boe.id).exists())
        self.assertEqual(RowDetails.objects.get(id=protected_row.id).bill_of_entry_id, source_boe.id)
        self.assertEqual(RowDetails.objects.get(id=movable_row.id).bill_of_entry_id, source_boe.id)
        self.assertFalse(RowDetails.objects.filter(bill_of_entry=target_boe, sr_number=movable_item).exists())
        self.assertEqual(InvoiceBOEAllocation.objects.get(id=allocation.id).row_details_id, protected_row.id)
        self.assertFalse(ReconciliationLog.objects.filter(action=ReconciliationLog.ACTION_MERGE_BOE).exists())

    def test_merge_rejection_identifies_all_protected_duplicate_rows(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        items = [self.make_item(license_obj, serial) for serial in (1, 2)]
        target_boe = self.make_boe(company)
        source_boe = self.make_boe(company)
        protected_rows = []
        trade = self.make_sale_trade(company)
        for item in items:
            self.make_debit_row(target_boe, item, cif_fc=Decimal("100.00"))
            row = self.make_debit_row(source_boe, item, cif_fc=Decimal("100.00"))
            line = self.make_trade_line(trade, item, cif_fc=Decimal("100.00"))
            create_invoice_boe_allocation(
                line, row, qty=DEC_0, cif_fc=Decimal("100.00"),
                cif_inr=Decimal("8450.00"), user=self.user,
            )
            protected_rows.append(row)

        response = self.client.post(
            reverse("reconciliation:reconciliation-merge-boe"),
            {"target_boe_id": target_boe.id, "source_boe_id": source_boe.id}, format="json",
        )

        self.assertEqual(response.status_code, 400, response.data)
        for row in protected_rows:
            self.assertIn(str(row.id), response.data["detail"])
            self.assertEqual(RowDetails.objects.get(id=row.id).bill_of_entry_id, source_boe.id)
        self.assertTrue(BillOfEntryModel.objects.filter(id=source_boe.id).exists())

    def test_merge_keeps_existing_unprotected_duplicate_behavior(self):
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        target_boe = self.make_boe(company)
        source_boe = self.make_boe(company)
        self.make_debit_row(target_boe, item, cif_fc=Decimal("100.00"))
        source_row = self.make_debit_row(source_boe, item, cif_fc=Decimal("100.00"))

        response = self.client.post(
            reverse("reconciliation:reconciliation-merge-boe"),
            {"target_boe_id": target_boe.id, "source_boe_id": source_boe.id}, format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(BillOfEntryModel.objects.filter(id=source_boe.id).exists())
        self.assertFalse(RowDetails.objects.filter(id=source_row.id).exists())
        self.assertEqual(RowDetails.objects.filter(bill_of_entry=target_boe, sr_number=item).count(), 1)

    def test_merge_rejects_duplicate_with_external_invoice_link(self):
        """External links also PROTECT RowDetails and must block deletion."""
        company = self.make_company()
        license_obj = self.make_license(company)
        item = self.make_item(license_obj, 1)
        target_boe = self.make_boe(company)
        source_boe = self.make_boe(company)
        self.make_debit_row(target_boe, item, cif_fc=Decimal("100.00"))
        source_row = self.make_debit_row(source_boe, item, cif_fc=Decimal("100.00"))
        link = ExternalInvoiceLink.objects.create(
            row_details=source_row,
            invoice_number="EXT-DB-02",
            qty=Decimal("100.0000"),
            cif_fc=Decimal("100.000"),
            cif_inr=Decimal("8450.000"),
        )

        response = self.client.post(
            reverse("reconciliation:reconciliation-merge-boe"),
            {"target_boe_id": target_boe.id, "source_boe_id": source_boe.id}, format="json",
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn(str(source_row.id), response.data["detail"])
        self.assertEqual(RowDetails.objects.get(id=source_row.id).bill_of_entry_id, source_boe.id)
        self.assertEqual(ExternalInvoiceLink.objects.get(id=link.id).row_details_id, source_row.id)
