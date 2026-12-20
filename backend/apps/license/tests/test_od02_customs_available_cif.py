"""OD-02 follow-up: the Customs figure is exposed as `customs_available_cif`.

Pins, against the approved rules (owner, 2026-11-15):
* `customs_available_cif` (additive) equals the customs engine value
  (`calculate_customs_balance`, i.e. the Customs Ledger's own total) on the
  balance-ledger customs summary, the reconciliation block and the balance
  snapshot — and the pre-existing keys keep their values;
* the financial Available CIF (`calculate_financial_balance`, signed per
  OD-01) is unchanged and stays distinct from the customs figure when the two
  legitimately diverge (sale trade; over-utilisation, where the customs engine
  keeps its floor-at-0 — OD-01b is still open);
* the balance Excel / PDF customs sections label the customs figure
  "Customs Available CIF", never "Available Balance"/"Available CIF".
"""
import io
import uuid
from decimal import Decimal

import openpyxl
from django.test import RequestFactory, TestCase
from pypdf import PdfReader
from rest_framework.test import APIClient

from apps.license.models import LicenseExportItemModel
from apps.license.services import balance_snapshot
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.services.exporters.license_balance_excel import build_balance_excel
from apps.license.services.exporters.license_balance_pdf import build_balance_pdf_response
from apps.license.services.license_balance_ledger_builder import LicenseBalanceLedgerBuilder
from apps.license.tests import test_balance_ledger_views as _ledger_view_tests
from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin
from apps.reconciliation.tests.test_reconciliation import ReconciliationFixtureMixin

CUSTOMS_LABEL = "Customs Available CIF"


class Od02CustomsAvailableCifTests(LicenseBalanceLedgerFixtureMixin, ReconciliationFixtureMixin, TestCase):
    _make_purchase_trade = _ledger_view_tests.FinancialLedgerOpeningBalanceGateTests._make_purchase_trade

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.make_superuser())

    # ---- fixtures ----------------------------------------------------------
    def _purchased_and_partly_sold(self):
        """Face value 50,000 acquired by a 50,000 PURCHASE, 20,000 sold, no
        BOEs — the customs engine ignores trades, the financial one does not."""
        company = self.make_company()
        licence = self.make_license(company)
        LicenseExportItemModel.objects.create(license=licence, cif_fc=Decimal("50000.00"))
        item = self.make_item(licence, 1)
        self._make_purchase_trade(company, item, cif_fc=Decimal("50000.00"))
        sale = self.make_sale_trade(company, invoice_number=f"SALE-{uuid.uuid4().hex[:6]}")
        self.make_trade_line(sale, item, cif_fc=Decimal("20000.00"))
        return licence

    def _over_utilised(self):
        """10,000 original − 15,000 BOE: financial is -5,000 (signed, OD-01);
        the customs engine keeps its floor-at-0 (OD-01b open)."""
        company = self.make_company()
        licence = self.make_license(company)
        LicenseExportItemModel.objects.create(license=licence, cif_fc=Decimal("10000.00"))
        item = self.make_item(licence, 1)
        self.make_debit_row(self.make_boe(company), item, cif_fc=Decimal("15000.00"))
        return licence

    def _simple(self):
        company = self.make_company()
        licence = self.make_license(company)
        LicenseExportItemModel.objects.create(license=licence, cif_fc=Decimal("50000.00"))
        item = self.make_item(licence, 1)
        self.make_debit_row(self.make_boe(company), item, cif_fc=Decimal("20000.00"))
        return licence

    def _ledger(self, licence):
        resp = self.client.get(f"/api/licenses/{licence.id}/balance-ledger/")
        self.assertEqual(resp.status_code, 200, resp.data)
        return resp.data

    # ---- API: additive key equals the customs engine ------------------------
    def test_customs_summary_exposes_customs_available_cif_equal_to_engine(self):
        licence = self._simple()
        customs_engine = LicenseBalanceCalculator.calculate_customs_balance(licence)
        self.assertEqual(customs_engine, Decimal("30000.00"))

        _rows, summary = LicenseBalanceLedgerBuilder.build_customs_ledger(licence)
        self.assertEqual(summary["customs_available_cif"], customs_engine)
        # Existing keys are kept, same value.
        self.assertEqual(summary["computed_balance"], customs_engine)
        self.assertEqual(summary["engine_balance"], customs_engine)

    def test_balance_ledger_endpoint_exposes_key_in_summary_and_reconciliation(self):
        licence = self._simple()
        customs_engine = LicenseBalanceCalculator.calculate_customs_balance(licence)
        data = self._ledger(licence)

        customs = data["customs_ledger"]["summary"]
        rec = data["reconciliation"]
        self.assertEqual(Decimal(str(customs["customs_available_cif"])), customs_engine)
        self.assertEqual(Decimal(str(customs["computed_balance"])), customs_engine)
        self.assertEqual(Decimal(str(rec["customs_available_cif"])), customs_engine)
        self.assertEqual(Decimal(str(rec["customs_ledger_balance"])), customs_engine)

    def test_customs_final_row_is_not_labelled_available_cif(self):
        licence = self._simple()
        rows, _summary = LicenseBalanceLedgerBuilder.build_customs_ledger(licence)
        final = next(r for r in rows if r["row_kind"] == "final")
        self.assertEqual(final["remarks"], CUSTOMS_LABEL)
        self.assertEqual(final["status"], "Balance Engine")  # unchanged
        self.assertNotIn("Licence Available CIF", [r.get("remarks") for r in rows])

    def test_reconciliation_fallback_path_exposes_key(self):
        licence = self._simple()
        financial_rows, financial_summary = LicenseBalanceLedgerBuilder.build_financial_ledger(licence, {}, {})
        rec = LicenseBalanceLedgerBuilder.build_reconciliation_summary(licence, financial_summary)
        customs_engine = LicenseBalanceCalculator.calculate_customs_balance(licence)
        self.assertEqual(rec["customs_available_cif"], customs_engine)
        self.assertEqual(rec["customs_ledger_balance"], customs_engine)

    def test_snapshot_exposes_key_equal_to_customs_available_balance(self):
        licence = self._simple()
        snap = balance_snapshot.get_snapshot(licence.id)
        customs_engine = LicenseBalanceCalculator.calculate_customs_balance(licence)
        self.assertEqual(snap["customs_available_cif"], customs_engine)
        self.assertEqual(snap["customs_available_balance"], customs_engine)
        self.assertEqual(snap["balance_cif"], LicenseBalanceCalculator.calculate_financial_balance(licence))
        self.assertIn("customs_available_cif", balance_snapshot._empty_snapshot())

    # ---- customs != financial: both shown distinctly -------------------------
    def test_sale_trade_licence_shows_both_figures_distinctly(self):
        licence = self._purchased_and_partly_sold()
        financial = LicenseBalanceCalculator.calculate_financial_balance(licence)
        customs = LicenseBalanceCalculator.calculate_customs_balance(licence)
        self.assertEqual(customs, Decimal("50000.00"))
        self.assertNotEqual(financial, customs)

        data = self._ledger(licence)
        fin = data["financial_ledger"]["summary"]
        self.assertEqual(Decimal(str(fin["computed_balance"])), financial)
        self.assertEqual(Decimal(str(data["license"]["current_balance_cif"])), financial)
        self.assertEqual(Decimal(str(data["reconciliation"]["financial_ledger_balance"])), financial)
        self.assertNotIn("customs_available_cif", fin)  # financial ledger untouched
        self.assertEqual(Decimal(str(data["customs_ledger"]["summary"]["customs_available_cif"])), customs)
        self.assertEqual(Decimal(str(data["reconciliation"]["customs_available_cif"])), customs)

    def test_over_utilised_financial_signed_customs_keeps_floor(self):
        licence = self._over_utilised()
        self.assertEqual(LicenseBalanceCalculator.calculate_financial_balance(licence), Decimal("-5000.00"))
        self.assertEqual(LicenseBalanceCalculator.calculate_customs_balance(licence), Decimal("0.00"))

        data = self._ledger(licence)
        fin = data["financial_ledger"]["summary"]
        self.assertEqual(Decimal(str(fin["computed_balance"])), Decimal("-5000.00"))
        self.assertTrue(fin["is_over_utilised"])
        self.assertEqual(Decimal(str(data["customs_ledger"]["summary"]["customs_available_cif"])), Decimal("0.00"))
        self.assertEqual(Decimal(str(data["reconciliation"]["customs_available_cif"])), Decimal("0.00"))

        snap = balance_snapshot.get_snapshot(licence.id)
        self.assertEqual(snap["balance_cif"], Decimal("-5000.00"))
        self.assertEqual(snap["financial_balance"], Decimal("-5000.00"))
        self.assertEqual(snap["customs_available_cif"], Decimal("0.00"))

    # ---- Excel / PDF labels ---------------------------------------------------
    def _customs_sheet_labels(self, licence):
        wb = openpyxl.load_workbook(io.BytesIO(build_balance_excel(licence).content))
        ws = wb["Customs Ledger"]
        return {ws.cell(row=r, column=1).value: ws.cell(row=r, column=2).value for r in range(1, 10)}

    def _pdf_text(self, licence):
        request = RequestFactory().get("/")
        request.user = self.make_superuser()
        response = build_balance_pdf_response(licence, request)
        body = b"".join(response.streaming_content) if getattr(response, "streaming", False) else response.content
        return " ".join(" ".join(page.extract_text() for page in PdfReader(io.BytesIO(body)).pages).split())

    def test_excel_customs_sheet_labels_customs_available_cif(self):
        licence = self._purchased_and_partly_sold()
        customs = LicenseBalanceCalculator.calculate_customs_balance(licence)
        labels = self._customs_sheet_labels(licence)
        self.assertIn(CUSTOMS_LABEL, labels)
        self.assertNotIn("Available Balance", labels)
        self.assertEqual(Decimal(str(labels[CUSTOMS_LABEL])), customs)

    def test_pdf_customs_section_labels_customs_available_cif(self):
        licence = self._purchased_and_partly_sold()
        customs = LicenseBalanceCalculator.calculate_customs_balance(licence)
        financial = LicenseBalanceCalculator.calculate_financial_balance(licence)
        text = self._pdf_text(licence)
        self.assertIn(f"{CUSTOMS_LABEL} ${customs:,.2f}", text)
        # The financial figure keeps its own label.
        self.assertIn(f"Current Available Balance ${financial:,.2f}", text)
