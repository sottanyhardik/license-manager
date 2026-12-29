from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Read-only: active plans whose quantity exceeds the plan group's quantity or whose CIF exceeds the licence's export CIF."

    def handle(self, *args, **options):
        from apps.license.services.plan_cap_audit import cap_violations

        rows = cap_violations()
        for row in rows[:50]:
            self.stdout.write(f"{row['kind']} licence={row['license_id']} group={row['group'][:40]!r} planned={row['planned']} cap={row['cap']}")
        self.stdout.write(f"violations: {len(rows)}")
        from apps.license.services.plan_cap_audit import debit_findings

        found = debit_findings()
        for row in found["over_consumed"][:20]:
            self.stdout.write(f"OVER plan={row['plan_id']} licence={row['license_id']} planned={row['planned']} used={row['used']}")
        for row in found["orphan_debits"][:20]:
            self.stdout.write(f"ORPHAN allotment_item={row['allotment_item_id']} licence={row['license_id']} target={row['target_item_id']} qty={row['qty']}")
        self.stdout.write(f"plan lines over-consumed: {len(found['over_consumed'])}  orphan PLAN debits: {len(found['orphan_debits'])}")
