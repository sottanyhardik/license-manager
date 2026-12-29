"""Item Pivot JSON report: query count must not grow with the number of licences."""
import re
import time
from datetime import date, timedelta
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from apps.core.constants import GE
from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel, PurchaseStatus
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.views.item_pivot_report import ItemPivotReportView


class ItemPivotQueryBudgetTests(TestCase):
    def setUp(self):
        self.company = CompanyModel.objects.create(iec="PVQB", name="Pivot QB")
        self.status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
        self.name = ItemNameModel.objects.create(name="PVQB ITEM")
        self.hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
        self.n = 0

    def _add_licences(self, count):
        for _ in range(count):
            self.n += 1
            lic = LicenseDetailsModel.objects.create(
                license_number=f"PVQB-{self.n:04d}", license_date=date.today() - timedelta(days=1),
                license_expiry_date=date.today() + timedelta(days=300), exporter=self.company, purchase_status=self.status)
            LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("1000"))
            for serial in (1, 2):
                item = LicenseImportItemsModel.objects.create(
                    license=lic, serial_number=serial, hs_code=self.hs, description=f"PP {serial}",
                    quantity=Decimal("100"), available_quantity=Decimal("100"), cif_fc=Decimal("100"))
                item.items.add(self.name)
                if serial == 1:
                    LicenseItemPlan.objects.create(license=lic, import_item=item, item_name=self.name,
                                                   planned_quantity=Decimal("50"), planned_cif_fc=Decimal("50"))

    def _measure(self):
        t = time.perf_counter()
        with CaptureQueriesContext(connection) as ctx:
            ItemPivotReportView().generate_report(min_balance=0, license_status="all")
        self.last = [q["sql"] for q in ctx.captured_queries]
        return len(ctx), (time.perf_counter() - t) * 1000

    def test_query_count_is_constant_in_licence_count(self):
        self._add_licences(1)
        q1, ms1 = self._measure()
        self._add_licences(19)
        q20, ms20 = self._measure()
        print(f"\nPIVOT-JSON N=1: {q1} queries {ms1:.0f}ms | N=20: {q20} queries {ms20:.0f}ms")
        import collections
        c = collections.Counter(re.sub(r"\d+", "N", x)[:230] for x in self.last)
        for k, v in c.most_common(4):
            print(v, k)
        assert q20 <= q1 + 2, (q1, q20)

    def test_excel_export_query_count_is_constant_in_licence_count(self):
        def export():
            t = time.perf_counter()
            with CaptureQueriesContext(connection) as ctx:
                resp = ItemPivotReportView().export_to_excel_streaming(min_balance=0, license_status="all")
                b"".join(resp.streaming_content)
            return len(ctx), (time.perf_counter() - t) * 1000
        self._add_licences(1)
        q1, ms1 = export()
        self._add_licences(19)
        q20, ms20 = export()
        print(f"\nPIVOT-XLSX N=1: {q1} queries {ms1:.0f}ms | N=20: {q20} queries {ms20:.0f}ms")
        assert q20 <= q1 + 2, (q1, q20)


class ItemPivotBadFilterTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.client.force_authenticate(get_user_model().objects.create_superuser(username="pvbad", email="pvbad@example.com", password="x"))

    def _get(self, params):
        return self.client.get("/api/reports/item-pivot/", params)

    def test_malformed_filters_return_400_not_500(self):
        for params in ({"expiry_date_from": "31-12-2026"}, {"expiry_date_to": "nope"}, {"company_ids": "1,abc"}):
            assert self._get(params).status_code == 400, params
