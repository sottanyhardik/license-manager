"""P8: the automation read paths must not grow queries with data volume (no N+1)."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.automation.services import jobs, reports
from apps.automation.steps.licence import JOB_TYPE
from apps.license.tests.test_import_item_mapping_approval import ApprovalFixture


def seed(licence_ids, n_failures, tag):
    for i in range(n_failures):
        j, _ = jobs.create_job(job_type="portal_fetch", key=f"{tag}-f{i}", max_attempts=1); jobs.claim(j.pk); jobs.fail(j.pk, "boom")
    for lid in licence_ids:
        j, _ = jobs.create_job(job_type=JOB_TYPE, key=f"{tag}-{lid}", payload={"license_id": lid}); jobs.claim(j.pk)
        jobs.succeed(j.pk, {"completed": {"verify": {"unmapped": 1, "blank_description": 0, "needs_verification": True},
                                           "reconcile": {"discrepancies": 1, "by_cause": {"RC3": 1}}}})


def count(fn):
    with CaptureQueriesContext(connection) as ctx:
        fn()
    return len(ctx)


class QueryBudgetTests(ApprovalFixture):
    def api(self):
        user = get_user_model().objects.create_user(username="qb_viewer")
        user.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
        c = APIClient(); c.force_authenticate(user)
        return c

    def test_dashboard_and_reports_do_not_grow_with_data(self):
        c = self.api()
        seed([self.lic.pk], 1, "a")
        small = (count(lambda: c.get("/api/automation/dashboard/")), count(lambda: reports.pipeline_summary()), count(reports.exceptions_csv))
        seed([self.other.pk, self.lic.pk], 30, "b")
        big = (count(lambda: c.get("/api/automation/dashboard/")), count(lambda: reports.pipeline_summary()), count(reports.exceptions_csv))
        assert all(b <= a for a, b in zip(small, big)), f"query count grew with data: {small} -> {big}"  # first call pays one-off auth lookups
        assert small[0] <= 14 and small[1] <= 3  # absolute ceilings: dashboard (incl. auth/perm) and the roll-up
