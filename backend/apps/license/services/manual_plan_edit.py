"""Reconcile one manual Planning group while preserving existing line identities."""

from collections import defaultdict
from decimal import Decimal

from apps.core.constants import DEC_0, DEC_000
from apps.license.models import LicenseItemPlan
from apps.license.services.canonical_planning_service import (
    CanonicalPlanningService,
    InvalidPlanInputError,
)
from apps.license.services.plan_enforcement import save_plan_lines_for_license
from apps.license.services.plan_grouping import plan_group_key
from apps.license.services.planning_item_groups import configured_planning_children, verified_norm_source_ids


class ManualPlanEdit:
    def __init__(self, license_obj, items_by_id, group_id, rows, opening_balance, *, configured_children=None, automatic_price=False):
        self.license = license_obj
        self.automatic_price = automatic_price
        source_groups = {item.id: plan_group_key(item) for item in items_by_id.values()}
        sources = items_by_id
        if group_id is not None:
            group_id = CanonicalPlanningService._strict_scalar_id(group_id, "planning_group")
            if group_id not in items_by_id:
                raise InvalidPlanInputError("Planning group does not belong to this licence.")
            sources = {
                source_id: source for source_id, source in items_by_id.items()
                if source_groups[source_id] == source_groups[group_id]
            }
        self.source_groups = source_groups
        children = configured_children if configured_children is not None else configured_planning_children(sources.values())
        self.parent_remaining = {
            source_id: max(sources[source_id].quantity, DEC_000) for source_id in children
        }
        unchecked = {
            row["import_item_id"]: sources[row["import_item_id"]]
            for row in rows
            if row["import_item_id"] in sources and row["import_item_id"] not in children
            and sources[row["import_item_id"]].confirmed_norm_parent_id
            and row["requested_quantity"] > DEC_000
        }
        unverified_sources = set(unchecked) - verified_norm_source_ids(unchecked.values())
        allowed_children = {
            source_id: {child["id"]: child for child in configured}
            for source_id, configured in children.items()
        }
        active = LicenseItemPlan.objects.select_for_update().filter(
            import_item__license=license_obj, is_active=True, is_deleted=False, is_cancelled=False,
        ).order_by("pk")
        self.plans = {plan.pk: plan for plan in active}
        by_child = defaultdict(list)
        for plan in self.plans.values():
            by_child[plan.import_item_id, plan.item_name_id].append(plan)

        self.changed_rows = []
        self.note_updates = {}
        seen_ids = set()
        seen_new_children = set()
        changing_ids = set()
        for row in rows:
            source_id, child_id = row["import_item_id"], row["item_name_id"]
            if source_id not in sources:
                raise InvalidPlanInputError("A submitted line belongs to a different planning group.")
            key = (source_id, child_id)
            child = allowed_children.get(source_id, {}).get(child_id)
            expected_membership = child.get("child_membership_id") if child else None
            submitted_membership = row.get("child_membership_id")
            if submitted_membership is not None:
                submitted_membership = CanonicalPlanningService._strict_scalar_id(
                    submitted_membership, "child_membership_id",
                )
            plan = None
            if row["existing_plan_id"] is not None:
                plan_id = CanonicalPlanningService._strict_scalar_id(
                    row["existing_plan_id"], "id",
                )
                plan = self.plans.get(plan_id)
                if plan is None or plan.import_item_id != source_id:
                    raise InvalidPlanInputError("The existing planning line has changed. Reload Planning.")
                if (source_id in allowed_children or plan.child_membership_id) and plan.item_name_id != child_id:
                    raise InvalidPlanInputError("A saved group line cannot be moved to a different product.")
            elif child or (group_id is None and by_child[key]):
                matches = [
                    candidate for candidate in by_child[key]
                    if candidate.child_membership_id in (None, expected_membership)
                    and not (expected_membership and (candidate.allocation_provenance or {}).get("item_name_review"))
                ]
                if len(matches) > 1:
                    raise InvalidPlanInputError("Select an existing planning line for this product.")
                if matches:
                    plan = matches[0]
                elif key in seen_new_children:
                    raise InvalidPlanInputError("A product can be added only once per import item.")
                seen_new_children.add(key)
            elif source_id in allowed_children:
                raise InvalidPlanInputError("Select a configured sub-item for the grouped import item.")

            if submitted_membership is not None and submitted_membership not in (
                expected_membership, plan.child_membership_id if plan else None,
            ):
                raise InvalidPlanInputError("The selected sub-item membership has changed. Reload Planning.")

            if plan:
                if plan.pk in seen_ids:
                    raise InvalidPlanInputError("A planning line can be submitted only once.")
                seen_ids.add(plan.pk)
                allocation_unchanged = (
                    plan.item_name_id == child_id
                    and plan.planned_quantity == row["requested_quantity"]
                    and Decimal((plan.allocation_provenance or {}).get("manual_requested_unit_price", plan.unit_price))
                    == row["requested_unit_price"]
                )
                if allocation_unchanged:
                    if (plan.note or "") != row["note"]:
                        self.note_updates[plan.pk] = row["note"]
                    continue
                changing_ids.add(plan.pk)
                row["existing_plan_id"] = plan.pk

            if row["requested_quantity"] > DEC_000 and (
                source_id in unverified_sources
                or (plan and plan.child_membership_id and plan.child_membership_id != expected_membership)
                or (plan and expected_membership and (plan.allocation_provenance or {}).get("item_name_review"))
            ):
                raise InvalidPlanInputError("Review this import item's selected SION and parent before planning.")

            if plan and plan.child_membership_id:
                row["norm_parent_id"] = plan.norm_parent_id
                row["child_membership_id"] = plan.child_membership_id
            else:
                row["norm_parent_id"] = child.get("norm_parent_id") if child else None
                row["child_membership_id"] = expected_membership
            self.changed_rows.append(row)

        self.remaining_cif = opening_balance
        positions = {}
        if automatic_price:
            from apps.license.services.planning_usage_reconciliation import reconcile_license_plans

            reconciliation = reconcile_license_plans(license_obj.pk, exclude_plan_ids=changing_ids)
            positions = reconciliation["plans"]
            self.remaining_cif = reconciliation["manual_opening_cif"]
        self.retained_group_quantities = defaultdict(lambda: DEC_000)
        for plan in self.plans.values():
            if plan.pk in changing_ids:
                continue
            position = positions.get(plan.pk, {})
            self.remaining_cif -= position.get("planning_cif_reservation", plan.planned_cif_fc)
            if plan.import_item_id in sources:
                self.retained_group_quantities[source_groups[plan.import_item_id]] += plan.planned_quantity
                self.record_allocation(sources[plan.import_item_id], plan.planned_quantity)
        self.remaining_cif = max(self.remaining_cif, DEC_0)

    def capacity_for(self, item, group_capacity):
        capacity = group_capacity - self.retained_group_quantities[self.source_groups[item.id]]
        return max(DEC_000, min(capacity, self.parent_remaining.get(item.id, capacity)))

    def record_allocation(self, item, quantity):
        if item.id in self.parent_remaining:
            self.parent_remaining[item.id] -= quantity

    def save(self, lines):
        new = []
        saved = []
        for plan_id, note in self.note_updates.items():
            plan = self.plans[plan_id]
            plan.note = note
            plan.save(update_fields=["note", "modified_on", "modified_by"])
            saved.append(plan)
        for line in lines:
            plan_id = line.pop("existing_plan_id", None)
            if plan_id is None:
                new.append(line)
                continue
            plan = self.plans[plan_id]
            if line["planned_quantity"] <= DEC_000 or plan.item_name_id != line["item_name"]:
                # Retain transaction links when the allocation is cleared or relabelled.
                plan.is_active = False
                plan.save(update_fields=["is_active", "modified_on", "modified_by"])
                if line["planned_quantity"] > DEC_000:
                    new.append(line)
                continue
            plan.license_id = self.license.pk
            plan.norm_parent_id = line["norm_parent_id"]
            plan.child_membership_id = line["child_membership_id"]
            plan.planned_quantity = line["planned_quantity"]
            plan.unit_price = line["unit_price"]
            plan.planned_cif_fc = line["planned_cif_fc"]
            plan.remaining_quantity = plan.planned_quantity
            plan.remaining_cif_fc = plan.planned_cif_fc
            plan.note = line["note"]
            if self.automatic_price:
                plan.allocation_provenance = {**(plan.allocation_provenance or {}), **line["allocation_provenance"]}
            plan.save(update_fields=[
                "license", "norm_parent", "child_membership", "planned_quantity", "unit_price", "planned_cif_fc",
                "remaining_quantity", "remaining_cif_fc", "note", "allocation_provenance", "modified_on", "modified_by",
            ])
            saved.append(plan)
        if new:
            saved.extend(save_plan_lines_for_license(self.license, new, delete_existing=False))
        if self.automatic_price:
            edited_ids = {line.get("existing_plan_id") for line in self.changed_rows if line["requested_quantity"] > DEC_000}
            changed = [plan for plan in saved if plan.pk in edited_ids or plan.pk not in self.plans]
            if changed:
                from apps.license.services.planning_usage_reconciliation import reconcile_license_plans

                positions = reconcile_license_plans(self.license.pk)["plans"]
                for plan in changed:
                    position = positions[plan.pk]
                    plan.allocation_provenance = {
                        **plan.allocation_provenance,
                        "manual_baseline_used_quantity": str(position["effective_used_quantity"]),
                    }
                LicenseItemPlan.objects.bulk_update(changed, ["allocation_provenance"])
        return saved


def reprice_manual_plans(lines, budget):
    """Reprice outstanding manual quantities in FIFO order from one CIF pool."""
    allocations = []
    for plan, position in sorted(lines, key=lambda pair: (pair[0].planning_rule_priority or 999999, pair[0].pk)):
        provenance = plan.allocation_provenance
        requested = Decimal(provenance["manual_requested_unit_price"])
        baseline = Decimal(provenance.get("manual_baseline_used_quantity", "0"))
        used = max(position["effective_used_quantity"] - baseline, DEC_000)
        quantity = max((plan.planned_quantity or DEC_000) - used, DEC_000)
        # First protect existing reservations, then allow a prior adjustment
        # to recover when CIF is released by a deletion or a reversal.
        _, price, cif, _ = CanonicalPlanningService._allocate_one(quantity, plan.unit_price, budget)
        allocations.append((position, quantity, requested, price, cif))
        budget -= cif
    for position, quantity, requested, price, cif in allocations:
        if quantity and requested > price:
            previous_cif = cif
            _, price, cif, _ = CanonicalPlanningService._allocate_one(quantity, requested, budget + previous_cif)
            budget += previous_cif - cif
        position.update({
            "effective_unit_price": price if quantity else DEC_0,
            "adjusted_planned_cif": cif,
            "manual_effective_quantity": quantity,
            "planning_cif_reservation": cif,
            "remaining_quantity": quantity,
            "remaining_cif": cif,
            "effective_remaining_quantity": quantity,
            "effective_remaining_cif": cif,
        })

