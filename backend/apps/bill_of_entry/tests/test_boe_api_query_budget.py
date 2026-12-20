"""Query-budget + value-parity tests for the BOE list/detail API.

Before the fix, every BOE row recomputed the whole licence financial balance
(`authoritative_available_cif`), so the query count grew with rows and BOEs
(1,208 queries per 25-row page on the dev dataset).  The count must now be
fixed, and the balance must still be the canonical, per-licence
`LicenseBalanceCalculator.calculate_financial_balance`.
"""
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.bill_of_entry.models import BillOfEntryModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin

QUERY_CEILING = 45  # fixed budget; independent of rows / BOEs / licences


class BoeApiQueryBudgetTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.client = APIClient()
        self.client.force_authenticate(self.make_superuser())
        self.licences = []

    def _licence(self, credit, debit):
        """Licence with `credit` export CIF and one BOE debit of `debit` (balance = credit - debit)."""
        lic = self.make_license(self.company)
        LicenseExportItemModel.objects.create(license=lic, cif_fc=credit)
        item = self.make_item(lic, 1)
        self.make_debit_row(self.make_boe(self.company), item, cif_fc=debit)
        self.licences.append(lic)
        return lic, item

    def _boe_with_rows(self, items):
        boe = self.make_boe(self.company)
        for item in items:
            self.make_debit_row(boe, item, cif_fc=Decimal("10.00"))
        return boe

    def _count(self, url):
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        return len(ctx.captured_queries), response

    def _grow(self, n):
        """Add n licences (one of them over-utilised) and n BOEs, each BOE spanning all new licences."""
        items = []
        for i in range(n):
            credit, debit = (Decimal("1000.00"), Decimal("1500.00")) if i == 0 else (Decimal("5000.00"), Decimal("100.00"))
            items.append(self._licence(credit, debit)[1])
        boes = [self._boe_with_rows(items) for _ in range(n)]
        return boes

    def test_list_query_count_does_not_grow_with_boes_rows_or_licences(self):
        self._grow(3)
        small, _ = self._count("/api/bill-of-entries/?is_invoice=all")
        self._grow(3)  # 6 licences / 6 BOEs / 36 rows
        large, response = self._count("/api/bill-of-entries/?is_invoice=all")
        self.assertGreaterEqual(len(response.data["results"]), 6)
        self.assertEqual(small, large)
        self.assertLessEqual(large, QUERY_CEILING)

    def test_detail_query_count_does_not_grow_with_rows(self):
        boes = self._grow(3)
        small, _ = self._count(f"/api/bill-of-entries/{boes[0].id}/")
        boes = self._grow(3)
        # Extend the same BOE to 6 more licences' rows.
        extra_items = [self._licence(Decimal("900.00"), Decimal("50.00"))[1] for _ in range(6)]
        for item in extra_items:
            self.make_debit_row(boes[0], item, cif_fc=Decimal("5.00"))
        large, response = self._count(f"/api/bill-of-entries/{boes[0].id}/")
        self.assertEqual(len(response.data["item_details"]), 3 + 6)  # 3 original rows + 6 extra
        self.assertEqual(small, large)
        self.assertLessEqual(large, QUERY_CEILING)

    def test_authoritative_available_cif_equals_canonical_financial_balance(self):
        boes = self._grow(4)
        negative = self.licences[0]
        # Sanity: the canonical engine is signed and this licence is over-utilised.
        self.assertLess(LicenseBalanceCalculator.calculate_financial_balance(negative), Decimal("0"))

        _, detail = self._count(f"/api/bill-of-entries/{boes[0].id}/")
        _, listing = self._count("/api/bill-of-entries/?is_invoice=all")
        rows = list(detail.data["item_details"])
        for boe in listing.data["results"]:
            rows.extend(boe["item_details"])
        self.assertTrue(rows)
        seen_negative = False
        for row in rows:
            lic = LicenseDetailsModel.objects.get(pk=row["license_id"])
            signed = LicenseBalanceCalculator.calculate_financial_balance(lic)
            # The row ceiling is the signed licence balance floored at 0 by the
            # canonical selector (executable CIF is never negative).
            self.assertEqual(Decimal(row["authoritative_available_cif"]), max(signed, Decimal("0")))
            seen_negative = seen_negative or signed < 0
        self.assertTrue(seen_negative)

    def test_batched_balance_map_equals_per_licence_signed_balance(self):
        self._grow(4)
        ids = [lic.pk for lic in self.licences]
        batched = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(ids)
        for lic in self.licences:
            self.assertEqual(batched[lic.pk], LicenseBalanceCalculator.calculate_financial_balance(lic))
        self.assertLess(batched[self.licences[0].pk], Decimal("0"))

    def test_totals_match_database_aggregates(self):
        boes = self._grow(3)
        _, response = self._count("/api/bill-of-entries/?is_invoice=all")
        by_id = {b["id"]: b for b in response.data["results"]}
        for boe in boes:
            fresh = BillOfEntryModel.objects.get(pk=boe.pk)
            body = by_id[boe.pk]
            self.assertEqual(Decimal(str(body["total_fc"])), fresh.get_total_fc)
            self.assertEqual(Decimal(str(body["total_inr"])), fresh.get_total_inr)
            self.assertEqual(Decimal(str(body["total_quantity"])), fresh.get_total_quantity)
