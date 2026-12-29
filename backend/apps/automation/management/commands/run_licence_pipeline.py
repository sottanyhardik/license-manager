"""Enqueue and run the licence pipeline for one licence, synchronously. Read-only unless a change is requested explicitly."""
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.automation import pipeline
from apps.automation.steps.licence import JOB_TYPE


class Command(BaseCommand):
    help = "Run snapshot -> (rule mapping) -> (replan) -> verify -> reconcile for one licence."

    def add_arguments(self, parser):
        parser.add_argument("license_number")
        parser.add_argument("--apply-rule-mapping", action="store_true", help="also apply SION planning rules to unmapped lines (writes mapping)")
        parser.add_argument("--request-replan", action="store_true", help="also queue a re-plan of the licence")

    def handle(self, *args, **opts):
        from apps.license.models import LicenseDetailsModel

        lic = LicenseDetailsModel.objects.filter(license_number=opts["license_number"]).first()
        if lic is None:
            raise CommandError(f"Unknown licence {opts['license_number']}")
        payload = {"license_id": lic.pk, "apply_rule_mapping": opts["apply_rule_mapping"], "request_replan": opts["request_replan"]}
        # One run per licence per day and per option set: re-running the same request returns the existing job.
        key = f"{lic.pk}:{date.today().isoformat()}:{int(opts['apply_rule_mapping'])}{int(opts['request_replan'])}"
        job, created = pipeline.enqueue(JOB_TYPE, key, payload)
        self.stdout.write(f"job {job.pk} ({'created' if created else 'existing'}) status={job.status}")
        out = pipeline.run(job.pk)
        if out is None:
            self.stdout.write("not runnable now (already finished, running, paused or waiting)")
            return
        self.stdout.write(f"status={out.status} attempts={out.attempts}")
        for name, detail in out.result.get("completed", {}).items():
            self.stdout.write(f"  {name}: {detail}")
        for name, why in out.result.get("skipped", {}).items():
            self.stdout.write(f"  {name}: skipped ({why})")
        if out.last_error:
            self.stdout.write(f"  last_error: {out.last_error}")
