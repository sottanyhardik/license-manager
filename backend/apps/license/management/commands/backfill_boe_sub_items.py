"""Review or apply attribution on specifically selected historical BOEs."""
from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from apps.license.services.item_group_attribution import attribute_boe_documents


class Command(BaseCommand):
    help = "Review existing BOE debit attribution, or record it with --apply."

    def add_arguments(self, parser):
        parser.add_argument("--boe-id", type=int, action="append", required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        document_ids = sorted(set(options["boe_id"]))
        if document_ids[0] < 1:
            raise CommandError("BOE IDs must be positive integers.")

        apply = options["apply"]
        counts = Counter()
        for offset in range(0, len(document_ids), 100):
            decisions = attribute_boe_documents(document_ids[offset:offset + 100], apply=apply)
            for (_, row_id), decision in decisions.items():
                if decision.pending_product:
                    self.stdout.write(
                        f"Row {row_id} | would create child {decision.pending_product!r} | {decision.exception}"
                    )
                    counts["pending"] += 1
                elif decision.exception:
                    self.stdout.write(f"Row {row_id} | {decision.exception}")
                    counts["exceptions"] += 1
                elif decision.child_id:
                    self.stdout.write(f"Row {row_id} | child {decision.child_id}")
                    counts["attributed"] += 1
                else:
                    counts["standalone"] += 1

        mode = "Applied" if apply else "Dry run"
        self.stdout.write(
            f"{mode} | {counts['attributed']} attributed | {counts['pending']} pending creation "
            f"| {counts['exceptions']} exceptions "
            f"| {counts['standalone']} standalone"
        )
