"""P5a: read-only Automation Dashboard API."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.automation.models import AutomationJob as J
from apps.automation.services import jobs

URL = "/api/automation/dashboard/"


def client(role="REPORT_VIEWER"):
    user = get_user_model().objects.create_user(username=f"u_{role or 'norole'}")
    if role:
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    c = APIClient()
    c.force_authenticate(user)
    return c


def seed():
    ok, _ = jobs.create_job(job_type="portal_fetch", key="ok"); jobs.claim(ok.pk); jobs.succeed(ok.pk, {"n": 1})
    dead, _ = jobs.create_job(job_type="portal_fetch", key="dead", max_attempts=1); jobs.claim(dead.pk)
    jobs.fail(dead.pk, "login failed password=hunter2")
    bad, _ = jobs.create_job(job_type="doc_extract", key="bad"); jobs.claim(bad.pk); jobs.fail(bad.pk, "corrupt pdf", retryable=False)
    hum, _ = jobs.create_job(job_type="portal_fetch", key="hum"); jobs.claim(hum.pk); jobs.need_human(hum.pk, reason=J.CAPTCHA, prompt="Solve it")
    jobs.create_job(job_type="doc_extract", key="pending")
    return dict(ok=ok, dead=dead, bad=bad, hum=hum)


@pytest.mark.django_db
class TestDashboardApi:
    def test_requires_a_reporting_role(self):
        assert APIClient().get(URL).status_code in (401, 403)
        assert client(role=None).get(URL).status_code == 403
        assert client().get(URL).status_code == 200

    def test_is_read_only(self):
        assert client().post(URL, {}, format="json").status_code in (403, 405)

    def test_counts_are_zero_filled_and_correct(self):
        seed()
        data = client().get(URL).data
        assert set(data["totals"]) == {s for s, _ in J.STATUS_CHOICES}
        assert data["totals"][J.SUCCEEDED] == 1 and data["totals"][J.DEAD] == 1 and data["totals"][J.FAILED] == 1
        assert data["totals"][J.NEEDS_HUMAN] == 1 and data["totals"][J.PENDING] == 1 and data["totals"][J.PAUSED] == 0

    def test_by_type_and_last_success(self):
        seed()
        rows = {r["job_type"]: r for r in client().get(URL).data["by_type"]}
        assert rows["portal_fetch"]["total"] == 3 and rows["portal_fetch"]["last_success_at"]
        assert rows["doc_extract"]["total"] == 2 and rows["doc_extract"]["last_success_at"] is None

    def test_lists_for_the_operator(self):
        j = seed()
        data = client().get(URL).data
        assert [h["id"] for h in data["needs_human"]] == [j["hum"].pk] and data["needs_human"][0]["reason"] == J.CAPTCHA
        failed = {f["id"]: f for f in data["recent_failures"]}
        assert set(failed) == {j["dead"].pk, j["bad"].pk}
        assert "hunter2" not in failed[j["dead"].pk]["last_error"]
        assert data["last_success_at"]

    def test_empty_system(self):
        data = client().get(URL).data
        assert sum(data["totals"].values()) == 0 and data["by_type"] == [] and data["last_success_at"] is None
