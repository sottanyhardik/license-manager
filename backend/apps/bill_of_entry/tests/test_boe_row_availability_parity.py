"""Bulk page availability == per-row effective_source_row_cif_available (exact)."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import RowDetails
from apps.bill_of_entry.services import boe_service
from apps.bill_of_entry.services.boe_row_availability import build_row_availability_map
from apps.license.models import LicenseExportItemModel
from apps.license.services.effective_cif_mode import effective_source_row_cif_available
from apps.reconciliation.tests.test_reconciliation import ReconciliationFixtureMixin

D = Decimal


def per_row(row):
    item = row.sr_number
    return str(effective_source_row_cif_available(
        licence=item.license,
        item=item,
        legacy_available=lambda: D(str(item.available_value_calculated or 0)),
    ))


class RowAvailabilityParityTests(ReconciliationFixtureMixin, TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(username="boe_av", password="x", email="a@example.com")
        self.company = self.make_company()
        self.port = self.make_port()

    def _licence(self, override, export_cif="1000.00"):
        lic = self.make_license(self.company)
        lic.individual_item_cif_override = override
        lic.save(update_fields=["individual_item_cif_override"])
        LicenseExportItemModel.objects.create(license=lic, cif_fc=D(export_cif))
        return lic

    def _item(self, lic, serial, cif):
        item = self.make_item(lic, serial)
        item.cif_fc = D(cif)
        item.save(update_fields=["cif_fc"])
        return item

    def _build(self):
        rows = []
        for override in (None, False, True):
            lic = self._licence(override)
            own = self._item(lic, 1, "300.00")        # own CIF
            none = self._item(lic, 2, "0.00")         # no own CIF
            over = self._item(lic, 3, "50.00")        # over-utilised
            boe = self.make_boe(self.company, port=self.port)
            rows.append(self.make_debit_row(boe, own, D("120.00")))
            rows.append(self.make_debit_row(boe, none, D("40.00")))
            rows.append(self.make_debit_row(boe, over, D("200.00")))
            hidden = self.make_boe(self.company, port=self.port)
            rows.append(self.make_debit_row(hidden, own, D("30.00")))
            boe_service.hide_boe(hidden, self.user, "parity")
            allot = AllotmentModel.objects.create(company=self.company, required_quantity=D("1000.00"))
            AllotmentItems.objects.create(
                allotment=allot, item=own, qty=D("10.000"), cif_fc=D("25.00"), cif_inr=D("2112.50"))
        return rows

    def _rows(self):
        return list(RowDetails.objects.select_related("sr_number__license"))

    def test_bulk_equals_per_row(self):
        self._build()
        rows = self._rows()
        self.assertTrue(rows)
        bulk = build_row_availability_map(rows)
        for row in rows:
            self.assertEqual(str(bulk[row.sr_number_id]), per_row(row), f"row {row.pk}")

    def test_modes_covered(self):
        self._build()
        modes = {r.sr_number.license.individual_item_cif_override for r in self._rows()}
        self.assertEqual(modes, {None, False, True})

    def _list_query_count(self, n_boes):
        from django.core.cache import cache
        cache.clear()
        client = APIClient()
        client.force_authenticate(self.user)
        with CaptureQueriesContext(connection) as ctx:
            resp = client.get("/api/bill-of-entries/?page_size=50")
        self.assertEqual(resp.status_code, 200)
        return len(ctx.captured_queries), resp.json()["results"]

    def test_list_values_match_per_row_and_count_is_row_independent(self):
        lic = self._licence(True)
        items = [self._item(lic, i, "300.00") for i in range(1, 4)]
        lic2 = self._licence(None)
        items += [self._item(lic2, i, "100.00") for i in range(1, 4)]

        def add(n):
            for _ in range(n):
                boe = self.make_boe(self.company, port=self.port)
                for it in items:
                    self.make_debit_row(boe, it, D("5.00"))

        add(1)
        q1, _ = self._list_query_count(1)
        add(9)
        q10, results = self._list_query_count(10)
        self.assertEqual(q1, q10, "query count must not grow with BOE/row count")
        expected = {r.pk: per_row(r) for r in self._rows()}
        got = {d["id"]: d["authoritative_available_cif"] for b in results for d in b["item_details"]}
        self.assertEqual(got, expected)
