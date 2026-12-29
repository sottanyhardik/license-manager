from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Read-only: active plans whose quantity exceeds the plan group's quantity or whose CIF exceeds the licence's export CIF."

    def handle(self, *args, **options):
        from apps.license.services.plan_cap_audit import cap_violations

        rows = cap_violations()
        for row in rows[:50]:
            self.stdout.write(f"{row['kind']} licence={row['license_id']} group={row['group'][:40]!r} planned={row['planned']} cap={row['cap']}")
        self.stdout.write(f"violations: {len(rows)}")
