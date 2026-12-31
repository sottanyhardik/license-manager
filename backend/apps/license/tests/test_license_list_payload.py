"""The licenses list omits the large condition_sheet text; detail still serves it."""
from django.test import TestCase
from rest_framework.test import APIClient

from apps.license.models import LicenseNotes
from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin


class LicenseListPayloadTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.make_superuser())
        self.license = self.make_license(self.make_company())
        LicenseNotes.objects.update_or_create(license=self.license, defaults={"condition_sheet": "CONDITION TEXT " * 50})

    def test_list_omits_condition_sheet_but_flags_it(self):
        rows = self.client.get("/api/licenses/?is_expired=all&flags__is_null=all&page_size=100").json()["results"]
        row = next(r for r in rows if r["id"] == self.license.id)
        self.assertNotIn("condition_sheet", row)
        self.assertTrue(row["has_condition_sheet"])

    def test_detail_still_returns_condition_sheet(self):
        data = self.client.get(f"/api/licenses/{self.license.id}/").json()
        self.assertIn("CONDITION TEXT", data["condition_sheet"])
