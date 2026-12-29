"""P7: licence-pipeline results rolled up for the dashboard and a CSV export (exception queue)."""
import csv
import io

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.automation.services import jobs, reports
from apps.automation.steps.licence import JOB_TYPE
from apps.license.tests.test_import_item_mapping_approval import ApprovalFixture


def finished(license_id, key, *, unmapped=0, blank=0, discrepancies=0, causes=None):
    job, _ = jobs.create_job(job_type=JOB_TYPE, key=key, payload={"license_id": license_id})
    jobs.claim(job.pk)
    return jobs.succeed(job.pk, {"completed": {
        "snapshot": {"import_lines": 5, "unmapped": unmapped, "blank_description": blank},
        "verify": {"unmapped": unmapped, "blank_description": blank, "needs_verification": unmapped > 0},
        "reconcile": {"licences_checked": 1, "import_items_checked": 5, "discrepancies": discrepancies, "by_cause": causes or {}}}, "skipped": {}})


class PipelineReportTests(ApprovalFixture):
    def test_latest_run_per_licence_and_exceptions_only(self):
        finished(self.lic.pk, "old", unmapped=9)
        finished(self.lic.pk, "new", unmapped=2, discrepancies=1, causes={"RC3": 1})
        finished(self.other.pk, "clean")
        data = reports.pipeline_summary()
        assert data["licences_checked"] == 2 and data["needs_verification"] == 1 and data["with_discrepancies"] == 1
        assert data["by_cause"] == {"RC3": 1}
        [row] = data["exceptions"]
        assert row["license_number"] == self.lic.license_number and row["unmapped"] == 2 and row["discrepancies"] == 1

    def test_failed_or_unfinished_runs_are_not_reported(self):
        job, _ = jobs.create_job(job_type=JOB_TYPE, key="x", payload={"license_id": self.lic.pk})
        jobs.claim(job.pk); jobs.fail(job.pk, "boom", retryable=False)
        assert reports.pipeline_summary()["licences_checked"] == 0

    def test_empty(self):
        assert reports.pipeline_summary() == {"licences_checked": 0, "needs_verification": 0, "with_discrepancies": 0, "by_cause": {}, "exceptions": []}

    def test_csv_rows(self):
        finished(self.lic.pk, "a", unmapped=2, discrepancies=1, causes={"RC3": 1})
        rows = list(csv.reader(io.StringIO(reports.exceptions_csv())))
        assert rows[0][:3] == ["license_number", "unmapped", "blank_description"]
        assert rows[1][0] == self.lic.license_number and rows[1][1] == "2" and "RC3" in rows[1][-2]


class PipelineReportApiTests(ApprovalFixture):
    def api(self, role="REPORT_VIEWER"):
        user = get_user_model().objects.create_user(username=f"pr_{role or 'x'}")
        if role:
            user.groups.add(Group.objects.get_or_create(name=role)[0])
        c = APIClient(); c.force_authenticate(user)
        return c

    def test_dashboard_carries_the_pipeline_block(self):
        finished(self.lic.pk, "a", unmapped=1)
        res = self.api().get("/api/automation/dashboard/")
        assert res.status_code == 200 and res.data["pipeline"]["needs_verification"] == 1

    def test_csv_download_and_permissions(self):
        finished(self.lic.pk, "a", unmapped=1)
        res = self.api().get("/api/automation/pipeline-report/")
        assert res.status_code == 200 and res["Content-Type"].startswith("text/csv") and self.lic.license_number in res.content.decode()
        assert "attachment" in res["Content-Disposition"]
        assert self.api(role=None).get("/api/automation/pipeline-report/").status_code == 403
