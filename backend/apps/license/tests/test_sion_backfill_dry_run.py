"""Read-only dry-run contract tests for historical SION backfill review."""
import json
import re
from decimal import Decimal
from io import StringIO

from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from apps.core.models import (
    ActivityLog, HeadSIONNormsModel, HSCodeModel, ItemNameModel, SionNormClassModel,
)
from apps.license.models import (
    LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan,
    SionPlanningRule,
)
from apps.license.services.sion_backfill_dry_run import SionBackfillDryRunService
from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin


WRITE_SQL = re.compile(r"^\s*(INSERT|UPDATE|DELETE|TRUNCATE|ALTER|DROP|CREATE)\b", re.I)


class SionBackfillDryRunTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company("Backfill Dry Run Co")
        head = HeadSIONNormsModel.objects.create(name="E132 Backfill")
        self.sion = SionNormClassModel.objects.create(
            head_norm=head, norm_class="E132", is_active=True,
        )
        self.target = ItemNameModel.objects.create(
            name="PREPARED SNACKS", sion_norm_class=self.sion,
        )
        self.matching_hs = HSCodeModel.objects.create(
            hs_code="001701", product_description="Sugar", unit_price=Decimal("2.00"),
            unit="kg",
        )
        self.other_hs = HSCodeModel.objects.create(
            hs_code="009999", product_description="Other", unit_price=Decimal("2.00"),
            unit="kg",
        )
        self.rule = SionPlanningRule.objects.create(
            sion=self.sion,
            stable_key="E132:DRY:001",
            name="E132 Dry Rule",
            version=1,
            expression={"operator": "AND", "conditions": [
                {"field": "HSN", "comparator": "CONTAINS", "value": "1701"},
            ]},
            max_unit_price=Decimal("2.00"),
            unit="kg",
            priority=1,
            is_active=True,
            strategy="STANDARD",
            execution_output="PREPARED SNACKS",
            import_item=self.target,
        )

    def _make_license_with_item(
        self, *, hs_code=None, export_cif=Decimal("1000.00"), quantity=Decimal("100.000"),
    ):
        license_obj = self.make_license(self.company)
        LicenseExportItemModel.objects.create(
            license=license_obj, norm_class=self.sion, cif_fc=export_cif,
        )
        item = LicenseImportItemsModel.objects.create(
            license=license_obj,
            serial_number=1,
            hs_code=hs_code or self.matching_hs,
            description="Sugar" if (hs_code or self.matching_hs) == self.matching_hs else "Other",
            unit="kg",
            quantity=quantity,
            available_quantity=quantity,
        )
        return license_obj, item

    def _make_plan(self, license_obj, item, *, quantity, price=Decimal("2.00"),
                   rule=None, planning_rule_version=1, planning_rule_priority=1):
        return LicenseItemPlan.objects.create(
            license=license_obj,
            import_item=item,
            item_name=self.target,
            planned_quantity=quantity,
            unit_price=price,
            planned_cif_fc=quantity * price,
            planning_rule=rule or self.rule,
            planning_rule_version=planning_rule_version,
            planning_rule_priority=planning_rule_priority,
        )

    def _write_sql_during(self, callback):
        with CaptureQueriesContext(connection) as queries:
            result = callback()
        writes = [
            query["sql"] for query in queries.captured_queries
            if WRITE_SQL.match(query["sql"])
        ]
        return result, writes

    def _plan_snapshot(self):
        return list(LicenseItemPlan.objects.order_by("pk").values(
            "pk", "license_id", "import_item_id", "planned_quantity",
            "unit_price", "planned_cif_fc", "is_active", "is_deleted",
            "is_cancelled", "planning_rule_id", "planning_rule_version",
            "allocation_provenance",
        ))

    def test_report_covers_new_change_unchanged_and_unmatched_without_writes(self):
        new_license, new_item = self._make_license_with_item()
        changed_license, changed_item = self._make_license_with_item()
        self._make_plan(changed_license, changed_item, quantity=Decimal("50.000"))
        unchanged_license, unchanged_item = self._make_license_with_item()
        self._make_plan(unchanged_license, unchanged_item, quantity=Decimal("100.000"))
        unmatched_license, unmatched_item = self._make_license_with_item(
            hs_code=self.other_hs,
        )
        self._make_plan(
            unmatched_license, unmatched_item, quantity=Decimal("10.000"),
            price=Decimal("2.00"),
        )
        plans_before = self._plan_snapshot()
        activity_before = ActivityLog.objects.count()
        rules_before = list(
            SionPlanningRule.objects.order_by("pk").values(
                "pk", "version", "is_active", "percentage_constraint",
                "cif_restriction_percentage", "rule_type", "rule_group_id",
            )
        )

        report, writes = self._write_sql_during(
            lambda: SionBackfillDryRunService.build_report(self.sion)
        )

        assert writes == []
        assert self._plan_snapshot() == plans_before
        assert ActivityLog.objects.count() == activity_before
        assert list(SionPlanningRule.objects.order_by("pk").values(
            "pk", "version", "is_active", "percentage_constraint",
            "cif_restriction_percentage", "rule_type", "rule_group_id",
        )) == rules_before

        assert report["read_only"] is True
        assert report["schema_proposal"]["storage"] == "EXISTING_MODELS_ONLY"
        assert report["schema_proposal"]["new_tables"] == 0
        summary = report["summary"]
        assert summary["eligible_licenses"] == 4
        assert summary["matched_licenses"] == 3
        assert summary["unmatched_licenses"] == 1
        assert summary["licenses_new"] == 1
        assert summary["licenses_changed"] == 1
        assert summary["licenses_unchanged"] == 1
        assert summary["current_planned_cif"] == "320.00"
        assert summary["projected_planned_cif"] == "620.00"
        assert summary["projected_planned_quantity"] == "310.000"
        assert summary["planned_cif_delta"] == "300.00"

        by_id = {row["license_id"]: row for row in report["licenses"]}
        assert by_id[new_license.pk]["change_status"] == "NEW"
        assert by_id[new_license.pk]["current_plan"]["line_count"] == 0
        assert by_id[new_license.pk]["proposed_plan"]["total_cif"] == "200.00"
        assert by_id[new_license.pk]["delta"]["planned_cif"] == "200.00"

        changed = by_id[changed_license.pk]
        assert changed["change_status"] == "CHANGE"
        assert changed["current_plan"]["total_quantity"] == "50.000"
        assert changed["proposed_plan"]["total_quantity"] == "100.000"
        assert changed["delta"]["planned_quantity"] == "50.000"
        assert changed["delta"]["planned_cif"] == "100.00"
        assert changed["reconciliation"]["adjusted_planned_cif"] == "100.00"

        unchanged = by_id[unchanged_license.pk]
        assert unchanged["change_status"] == "NO_CHANGE"
        assert unchanged["delta"]["planned_cif"] == "0.00"
        assert unchanged["exceptions"] == []

        unmatched = report["unmatched_licenses"][0]
        assert unmatched["license_id"] == unmatched_license.pk
        assert unmatched["status"] == "SKIPPED_NO_MATCH"
        assert unmatched["current_plan"]["total_cif"] == "20.00"
        assert unmatched["projected_plan"]["total_cif"] == "20.00"
        codes = [row["code"] for row in unmatched["exceptions"]]
        assert "SKIPPED_NO_MATCH" in codes
        assert "UNMATCHED_LICENSE_RETAINS_ACTIVE_PLANS" in codes

        affected_ids = {row["license_id"] for row in report["affected_licenses"]}
        assert affected_ids == {
            new_license.pk, changed_license.pk, unmatched_license.pk,
        }

    def test_report_flags_boe_actual_usage_and_unmapped_reconciliation(self):
        license_obj, item = self._make_license_with_item()
        self._make_plan(license_obj, item, quantity=Decimal("100.000"))
        boe = self.make_boe(self.company)
        self.make_debit_row(
            boe, item, cif_fc=Decimal("40.00"), qty=Decimal("20.000"),
        )

        report, writes = self._write_sql_during(
            lambda: SionBackfillDryRunService.build_report(self.sion)
        )

        assert writes == []
        row = report["licenses"][0]
        assert row["change_status"] == "CHANGE"
        assert row["proposed_plan"]["total_quantity"] == "80.000"
        reconciliation = row["reconciliation"]
        assert reconciliation["actual_boe_cif"] == "40.00"
        assert reconciliation["actual_total_cif"] == "40.00"
        assert reconciliation["actual_balance_cif"] == "960.00"
        assert reconciliation["unmapped_usage_count"] == 1
        assert reconciliation["unmapped_usage_cif"] == "40.00"
        codes = [exception["code"] for exception in row["exceptions"]]
        assert "UNMAPPED_ACTUAL_USAGE" in codes
        assert "ACTUAL_USAGE_EXCEEDS_PLAN" not in codes

    def test_command_json_is_read_only_and_changes_only_filters_unchanged(self):
        changed_license, changed_item = self._make_license_with_item()
        self._make_plan(changed_license, changed_item, quantity=Decimal("50.000"))
        unchanged_license, unchanged_item = self._make_license_with_item()
        self._make_plan(unchanged_license, unchanged_item, quantity=Decimal("100.000"))

        out = StringIO()
        call_command(
            "sion_backfill_dry_run", "--sion", "E132", "--json", stdout=out,
        )
        data = json.loads(out.getvalue())
        assert data["read_only"] is True
        assert data["summary"]["matched_licenses"] == 2
        assert data["summary"]["licenses_unchanged"] == 1
        assert {row["license_id"] for row in data["licenses"]} == {
            changed_license.pk, unchanged_license.pk,
        }

        filtered = StringIO()
        call_command(
            "sion_backfill_dry_run", "--sion", "E132", "--changes-only", "--json",
            stdout=filtered,
        )
        filtered_data = json.loads(filtered.getvalue())
        assert [row["license_id"] for row in filtered_data["licenses"]] == [
            changed_license.pk,
        ]
        assert filtered_data["summary"]["licenses_unchanged"] == 1

        human = StringIO()
        call_command("sion_backfill_dry_run", "--sion", "E132", "--changes-only",
                     stdout=human)
        text = human.getvalue()
        assert "DRY RUN - read-only" in text
        assert "no database records were written." in text
        assert changed_license.license_number in text
        assert unchanged_license.license_number not in text

    def test_command_requires_active_rules_and_supports_license_scope(self):
        first_license, _ = self._make_license_with_item()
        self._make_license_with_item()
        out = StringIO()
        call_command(
            "sion_backfill_dry_run", "--sion", "E132", "--json",
            "--license", first_license.license_number, stdout=out,
        )
        data = json.loads(out.getvalue())
        assert data["summary"]["eligible_licenses"] == 1
        assert data["licenses"][0]["license_id"] == first_license.pk
        assert data["licenses"][0]["license_number"] == first_license.license_number

        self.rule.is_active = False
        self.rule.save(update_fields=("is_active",))
        with self.assertRaisesMessage(CommandError, "no active saved rules"):
            call_command("sion_backfill_dry_run", "--sion", "E132", stdout=StringIO())
        assert not LicenseItemPlan.objects.exists()
