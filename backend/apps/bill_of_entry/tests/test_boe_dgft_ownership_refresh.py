from unittest import mock

from django.test import TestCase

from apps.bill_of_entry.tasks import _refresh
from apps.bill_of_entry.tests.test_boe_api_contract import BOE_URL, BoeApiFixtureMixin

URL = f"{BOE_URL}fetch-dgft-ownership/"
CREDS = "apps.license.management.commands.update_license_ownership.get_dgft_ownership_credentials"


class BoeDgftOwnershipRefreshTests(BoeApiFixtureMixin, TestCase):
    def setUp(self):
        self.client = self.client_for(self.make_role_user("BOE_MANAGER"))
        self.company = self.make_company()
        self.license = self.make_license(self.company)
        self.item = self.make_item(self.license, 1)

    def _boe(self):
        self.client.post(BOE_URL, {
            "bill_of_entry_number": "7002001", "bill_of_entry_date": "2026-01-15", "port": self.make_port().id,
            "company": self.company.id, "exchange_rate": "84.5000", "item_details": [self.row_payload(self.item)],
        }, format="json")

    def test_post_queues_one_job_for_every_licence_with_a_boe_and_get_reports_progress(self):
        self._boe()
        with mock.patch(CREDS, return_value=("a", "b", "c", "d")), \
                mock.patch("apps.bill_of_entry.tasks.refresh_boe_licence_ownership.delay", return_value=mock.Mock(id="job1")) as delay:
            res = self.client.post(URL)
        assert res.status_code == 202 and res.data["total"] == 1
        delay.assert_called_once_with([self.license.pk])
        with mock.patch("apps.bill_of_entry.tasks.refresh_boe_licence_ownership.AsyncResult",
                        return_value=mock.Mock(state="PROGRESS", info={"total": 1, "updated": 0, "failed": 0})):
            assert self.client.get(URL, {"token": res.data["token"]}).data["state"] == "running"
        assert self.client.get(URL, {"token": "bad"}).status_code == 404

    def test_no_credentials_is_503_and_no_boes_is_a_noop(self):
        assert "No licences" in self.client.post(URL).data["detail"]
        self._boe()
        with mock.patch(CREDS, return_value=(None, None, None, None)):
            assert self.client.post(URL).status_code == 503

    def test_refresh_counts_success_failure_and_exceptions_without_stopping(self):
        self._boe()
        task = mock.Mock()
        with mock.patch("apps.license.management.commands.update_license_ownership.fetch_and_update_ownership",
                        side_effect=RuntimeError("boom")):
            result = _refresh(task, [self.license.pk, 999999])
        assert result == {"total": 2, "updated": 0, "failed": 2}


class LicenceListDgftOwnershipRefreshTests(BoeApiFixtureMixin, TestCase):
    def test_licence_list_post_queues_the_filtered_licences(self):
        from django.contrib.auth.models import Group
        user = self.make_role_user("LICENSE_MANAGER")
        company = self.make_company()
        lic = self.make_license(company)
        with mock.patch(CREDS, return_value=("a", "b", "c", "d")), \
                mock.patch("apps.bill_of_entry.tasks.refresh_boe_licence_ownership.delay", return_value=mock.Mock(id="j")) as delay:
            res = self.client_for(user).post("/api/licenses/fetch-dgft-ownership/")
        assert res.status_code == 202, res.data
        assert lic.pk in delay.call_args.args[0]


class LicenceExcelOwnerColumnsTests(BoeApiFixtureMixin, TestCase):
    def test_licence_excel_has_current_owner_name_and_latest_transfer(self):
        import io

        import openpyxl

        from apps.license.models import LicenseOwnership
        owner = self.make_company()
        owner.name = "EXCEL OWNER LTD"
        owner.save(update_fields=["name"])
        lic = self.make_license(self.make_company())
        LicenseOwnership.objects.update_or_create(license=lic, defaults={"current_owner": owner})
        res = self.client_for(self.make_role_user("LICENSE_MANAGER")).get("/api/licenses/export/?_export=xlsx&is_expired=all&flags__is_null=")
        assert res.status_code == 200
        sheet = openpyxl.load_workbook(io.BytesIO(res.content)).active
        headers = [c.value for c in sheet[1]]
        assert "Latest Transfer" in headers and "Current Owner Name" in headers
        owners = [r[headers.index("Current Owner Name")] for r in sheet.iter_rows(min_row=2, values_only=True)]
        assert "EXCEL OWNER LTD" in owners
