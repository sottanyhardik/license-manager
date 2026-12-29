"""P6: the licence pipeline steps — read-only by default, mutating steps only when the run asks for them."""
from unittest import mock

from apps.automation import pipeline as pl
from apps.automation.models import AutomationJob as J
from apps.license.models import LicenseImportItemsModel
from apps.license.tests.test_import_item_mapping_approval import ApprovalFixture

RULES = "apps.license.services.product_intelligence.rule_auto_mapping.map_licence_by_rules"
REPLAN = "apps.license.services.replan_requests.request_license_replan"


class LicencePipelineTests(ApprovalFixture):
    def run_pipeline(self, **payload):
        job, _ = pl.enqueue("licence_pipeline", f"{self.lic.pk}:t", payload={"license_id": self.lic.pk, **payload})
        return pl.run(job.pk)

    def test_default_run_is_read_only(self):
        before = list(LicenseImportItemsModel.objects.values_list("pk", "mapping_source_revision"))
        with mock.patch(RULES) as rules, mock.patch(REPLAN) as replan:
            out = self.run_pipeline()
        assert out.status == J.SUCCEEDED
        rules.assert_not_called(); replan.assert_not_called()
        assert out.result["skipped"].keys() == {"map_by_rules", "request_replan"}
        assert list(LicenseImportItemsModel.objects.values_list("pk", "mapping_source_revision")) == before

    def test_snapshot_and_verify_count_unmapped_lines(self):
        out = self.run_pipeline()
        snap, verify = out.result["completed"]["snapshot"], out.result["completed"]["verify"]
        assert snap["import_lines"] == LicenseImportItemsModel.objects.filter(license=self.lic).count()
        assert verify["unmapped"] == snap["unmapped"] > 0 and verify["needs_verification"] is True

    def test_opt_in_mapping_and_replan_run(self):
        with mock.patch(RULES, return_value={"mapped": 2}) as rules, mock.patch(REPLAN) as replan:
            out = self.run_pipeline(apply_rule_mapping=True, request_replan=True)
        rules.assert_called_once_with(self.lic.pk, None)
        assert replan.call_args.kwargs["license_id"] == self.lic.pk and replan.call_args.kwargs["reason"] == "automation_pipeline"
        assert out.result["completed"]["map_by_rules"] == {"mapped": 2} and "request_replan" in out.result["completed"]

    def test_missing_licence_fails_without_retry(self):
        job, _ = pl.enqueue("licence_pipeline", "999999:t", payload={"license_id": 999999})
        assert pl.run(job.pk).status == J.FAILED

    def test_reconcile_step_reports_discrepancy_count_and_rolls_back(self):
        fake = mock.Mock(licences_checked=1, import_items_checked=3, discrepancies=[1, 2], notes=[])
        fake.by_cause.return_value = {"x": {"count": 2}}
        with mock.patch("apps.license.services.cross_surface_reconciliation.collect_surfaces", return_value=fake) as cs:
            out = self.run_pipeline()
        assert cs.call_args.kwargs["include_pivot"] is False
        rec = out.result["completed"]["reconcile"]
        assert rec["discrepancies"] == 2 and rec["by_cause"] == {"x": 2}


class CommandTests(ApprovalFixture):
    def test_command_runs_the_pipeline_read_only_and_is_idempotent(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("run_licence_pipeline", self.lic.license_number, stdout=out)
        text = out.getvalue()
        assert "status=SUCCEEDED" in text and "snapshot:" in text and "map_by_rules: skipped" in text
        again = StringIO()
        call_command("run_licence_pipeline", self.lic.license_number, stdout=again)
        assert "(existing)" in again.getvalue() and "not runnable now" in again.getvalue()

    def test_batch_mode_and_argument_check(self):
        from io import StringIO

        import pytest
        from django.core.management import CommandError, call_command

        out = StringIO()
        call_command("run_licence_pipeline", "--active", "--limit", "1", stdout=out)
        assert out.getvalue().count("job ") == 1 and "status=SUCCEEDED" in out.getvalue()
        with pytest.raises(CommandError):
            call_command("run_licence_pipeline")
