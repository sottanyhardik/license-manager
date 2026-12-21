"""Read-only: counts for Plan All / Plan Active scope. Writes nothing and starts no job."""
import json

from django.core.management.base import BaseCommand

from apps.license.services.global_planning import scope_report


class Command(BaseCommand):
    help = "Report licence counts for the global Plan All / Plan Active scope (read-only)."

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(scope_report(), indent=2, default=str))
