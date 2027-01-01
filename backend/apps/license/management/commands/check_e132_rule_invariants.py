"""Read-only: verify the E132 split (PKO 40% / CHEESE 60%) and its independent standalone rules by meaning, not id."""
from django.core.management.base import BaseCommand, CommandError

from apps.license.services.e132_rule_invariants import check_rule_invariants


class Command(BaseCommand):
    help = "Check E132 rule invariants (split 40/60 + independent standalone PKO/CHEESE). Exits non-zero on violation."

    def add_arguments(self, parser):
        parser.add_argument("--norm", default="E132")

    def handle(self, *args, **options):
        problems, warnings = check_rule_invariants(options["norm"])
        for w in warnings:
            self.stdout.write(self.style.WARNING(f"WARNING: {w}"))
        if problems:
            for p in problems:
                self.stderr.write(self.style.ERROR(f"VIOLATION: {p}"))
            raise CommandError(f"{len(problems)} invariant violation(s) for {options['norm']}")
        self.stdout.write(self.style.SUCCESS(f"{options['norm']} rule invariants hold"))
