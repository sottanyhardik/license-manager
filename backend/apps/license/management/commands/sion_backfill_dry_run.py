"""Read-only SION historical backfill dry run.

Prints the complete before/after plan proposal and reconciliation exceptions
from saved database rules.  This command never writes plans, rule versions or
audit rows; review its output before any separate backfill approval.
"""
import json

from django.core.management.base import BaseCommand, CommandError

from apps.core.models import SionNormClassModel
from apps.license.models import LicenseDetailsModel
from apps.license.services.sion_backfill_dry_run import SionBackfillDryRunService
from apps.license.services.sion_planning_execution import PlannerConfigurationError


class Command(BaseCommand):
    help = (
        "Report a read-only SION historical backfill comparison using saved "
        "database rules and canonical reconciliation."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--sion",
            dest="sion_code",
            required=True,
            type=str.upper,
            metavar="SION",
            help="Selected SION (for example E132).",
        )
        parser.add_argument(
            "--license",
            dest="license_number",
            metavar="LICENSE_NUMBER",
            help="Optionally restrict the report to one license number.",
        )
        parser.add_argument(
            "--changes-only",
            action="store_true",
            help="Omit unchanged matched licenses (exceptions are still included).",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            dest="json_output",
            help="Emit the complete machine-readable report as JSON.",
        )

    def handle(self, *args, **options):
        code = options["sion_code"]
        try:
            sion = SionNormClassModel.objects.get(norm_class__iexact=code)
        except SionNormClassModel.DoesNotExist as exc:
            raise CommandError(f"Unknown SION {code!r}.") from exc
        except SionNormClassModel.MultipleObjectsReturned as exc:
            raise CommandError(
                f"SION {code!r} is not unique in the canonical master."
            ) from exc

        license_ids = None
        license_number = options.get("license_number")
        if license_number:
            ids = list(
                LicenseDetailsModel.objects.filter(license_number=license_number)
                .order_by("pk").values_list("pk", flat=True)
            )
            if not ids:
                raise CommandError(f"License {license_number!r} not found.")
            if len(ids) != 1:
                raise CommandError(
                    f"License number {license_number!r} is ambiguous; use a unique number."
                )
            license_ids = ids

        try:
            report = SionBackfillDryRunService.build_report(
                sion,
                license_ids=license_ids,
                include_unchanged=not options["changes_only"],
            )
        except (PlannerConfigurationError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        if options["json_output"]:
            self.stdout.write(json.dumps(report, indent=2, sort_keys=True, default=str))
            return

        self._write_human_report(report)

    def _write_human_report(self, report):
        summary = report["summary"]
        configuration = report["configuration"]
        style = self.style
        self.stdout.write(style.MIGRATE_HEADING(
            "SION historical backfill DRY RUN - read-only"
        ))
        self.stdout.write(f"  SION                       : {report['sion']['norm_class']} "
                          f"(id={report['sion']['id']})")
        self.stdout.write(f"  Configuration fingerprint  : {configuration['config_fingerprint']}")
        self.stdout.write(
            f"  Active rules (resolved)    : {configuration['resolved_active_rule_count']}"
        )
        self.stdout.write(
            f"  Active rule rows           : {configuration['active_rule_rows']}"
        )
        self.stdout.write(
            f"  Historical rule rows       : {configuration['historical_rule_rows']}"
        )
        profile = configuration["profile"]
        self.stdout.write(
            "  Planning profile           : "
            + (f"id={profile['id']} v{profile['version']} "
               f"actions={profile['action_count']}"
               if profile else "absent (rule expressions only)")
        )
        if configuration["ignored_duplicate_active_rules"]:
            self.stdout.write(style.WARNING(
                "  Duplicate active rule rows : "
                + str(len(configuration["ignored_duplicate_active_rules"]))
            ))
        self.stdout.write("")
        self.stdout.write(style.MIGRATE_HEADING("Before / after summary"))
        self.stdout.write(f"  Eligible licenses          : {summary['eligible_licenses']}")
        self.stdout.write(f"  Matched licenses           : {summary['matched_licenses']}")
        self.stdout.write(f"  Unmatched licenses         : {summary['unmatched_licenses']}")
        self.stdout.write(f"  Affected licenses          : {summary['affected_licenses']}")
        self.stdout.write(
            f"  New / Changed / Shortage   : {summary['licenses_new']} / "
            f"{summary['licenses_changed']} / {summary['licenses_shortage']}"
        )
        self.stdout.write(
            f"  Unchanged / Skipped        : {summary['licenses_unchanged']} / "
            f"{summary['licenses_skipped']}"
        )
        self.stdout.write(
            f"  Current plan lines         : {summary['current_plan_lines']} "
            f"({summary['current_planned_quantity']} qty, "
            f"{summary['current_planned_cif']} CIF)"
        )
        self.stdout.write(
            f"  Projected plan lines       : {summary['proposed_plan_lines']} proposed "
            f"({summary['projected_planned_quantity']} qty, "
            f"{summary['projected_planned_cif']} CIF)"
        )
        self.stdout.write(
            f"  Projected delta            : qty {summary['planned_quantity_delta']}, "
            f"CIF {summary['planned_cif_delta']}"
        )
        self.stdout.write(
            f"  Exceptions                 : {summary['exception_count']}"
        )
        self.stdout.write(
            f"  Manual review licenses     : {summary['manual_review_licenses']}"
        )
        if summary["exception_counts"]:
            for code, count in summary["exception_counts"].items():
                self.stdout.write(f"    - {code}: {count}")
        if report["global_exceptions"]:
            self.stdout.write("")
            self.stdout.write(style.WARNING("Global exceptions"))
            for exception in report["global_exceptions"]:
                self.stdout.write(
                    f"  - {exception['code']}: {exception.get('detail', '')}"
                )

        matched_by_id = {row["license_id"]: row for row in report["licenses"]}
        unmatched_by_id = {
            row["license_id"]: row for row in report["unmatched_licenses"]
        }
        self.stdout.write("")
        self.stdout.write(style.MIGRATE_HEADING("Affected licenses"))
        if not report["affected_licenses"]:
            self.stdout.write("  None.")
        for affected in report["affected_licenses"]:
            license_id = affected["license_id"]
            if license_id in matched_by_id:
                row = matched_by_id[license_id]
                current = row["current_plan"]
                proposed = row["proposed_plan"]
                delta = row["delta"]
                self.stdout.write(
                    f"  - {row['license_number']} (id={license_id}) "
                    f"{row['change_status']}: "
                    f"qty {current['total_quantity']} -> {proposed['total_quantity']} "
                    f"(delta {delta['planned_quantity']}), "
                    f"CIF {current['total_cif']} -> {proposed['total_cif']} "
                    f"(delta {delta['planned_cif']})"
                )
                reconciliation = row.get("reconciliation")
                if reconciliation:
                    self.stdout.write(
                        f"      reconciliation: "
                        f"adjusted={reconciliation['adjusted_planned_cif']} "
                        f"remaining_qty={reconciliation['remaining_quantity']} "
                        f"actual_boe={reconciliation['actual_boe_cif']} "
                        f"actual_allotment={reconciliation['actual_allotment_cif']} "
                        f"statuses={reconciliation['status_counts']}"
                    )
                if row["exceptions"]:
                    self.stdout.write(
                        "      exceptions: "
                        + ", ".join(exception["code"] for exception in row["exceptions"])
                    )
            elif license_id in unmatched_by_id:
                row = unmatched_by_id[license_id]
                current = row["current_plan"]
                self.stdout.write(
                    f"  - {row['license_number']} (id={license_id}) "
                    f"{row['status']}: retained "
                    f"{current['line_count']} active line(s), "
                    f"qty {current['total_quantity']}, CIF {current['total_cif']}"
                )
                if row["exceptions"]:
                    self.stdout.write(
                        "      exceptions: "
                        + ", ".join(exception["code"] for exception in row["exceptions"])
                    )
        self.stdout.write("")
        self.stdout.write(style.MIGRATE_HEADING(
            "Dry run complete: no database records were written."
        ))
