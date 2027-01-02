"""What-if preview of a pivot rule change: which DFIAs would land in a different pivot column.

Replays the pivot's own classifier over the import lines of the DFIAs the Item Pivot shows by default
(active, not expired more than 30 days) under the saved rules and under the proposed rules, and reports
every line whose column differs. Nothing is written and the shared rule cache is never touched.

Approximation: a line is classified from its own HSN and description under its licence's SION norm.
The pivot may classify a merged planned cell from a source item's description or the planned item name,
so a rare planned-only difference can still occur; the preview answers "which lines would move".
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from django.db.models import OuterRef, Subquery
from django.utils import timezone

from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel, PivotCategoryRule
from apps.license.services.pivot_rule_defaults import RuleRow, default_rules
from apps.license.services.product_classification import classify_product
from apps.core.business_rules.policy import active_licence_q

UNCLASSIFIED = None
MAX_MOVES = 40
EXAMPLES_PER_MOVE = 3
LICENCES_PER_EXAMPLE = 8


def to_row(rule: PivotCategoryRule) -> RuleRow:
    return RuleRow(
        category=rule.category, condition=rule.condition, norm_scope=rule.norm_scope, stage=rule.stage,
        priority=rule.priority, outcome=rule.outcome, resolution=rule.resolution, key=rule.key,
        reason=rule.reason, multi_signals=tuple(rule.multi_signals or ()), sort_order=rule.sort_order,
    )


class StaleOrder(ValueError):
    """The ids of a reorder are not exactly the rules of that scope and stage any more."""


def rule_sets(*, upsert: PivotCategoryRule | None = None, delete_id: int | None = None,
              reorder: tuple[str, int, list[int]] | None = None):
    """(current, proposed) active rule sets. ``upsert`` is an unsaved/edited instance (new when it has no pk);
    ``reorder`` is (norm scope, stage, rule ids in the proposed order), renumbered 10, 20, 30... like the save."""
    saved = list(PivotCategoryRule.objects.all())
    if not saved:  # the engine's own fallback while the table is empty
        return default_rules(), default_rules()
    current = tuple(to_row(r) for r in saved if r.is_active)
    if reorder is not None:
        scope, stage, ids = reorder
        group = {r.pk for r in saved if r.norm_scope == scope and r.stage == stage}
        if len(ids) != len(set(ids)) or set(ids) != group:
            raise StaleOrder("The list changed. Reload the rules and try again.")
        priority = {pk: (i + 1) * 10 for i, pk in enumerate(ids)}
        return current, tuple(replace(to_row(r), priority=priority.get(r.pk, r.priority)) for r in saved if r.is_active)
    kept = [r for r in saved if r.pk != delete_id and not (upsert is not None and upsert.pk == r.pk)]
    if upsert is not None:
        kept.append(upsert)
    return current, tuple(to_row(r) for r in kept if r.is_active)


def pivot_lines():
    """(licence id, licence number, hsn, description, norm) for every import line the pivot would show."""
    norm = Subquery(
        LicenseExportItemModel.objects.filter(license=OuterRef("license_id"), norm_class__isnull=False)
        .order_by("id").values("norm_class__norm_class")[:1]
    )
    return (
        LicenseImportItemsModel.objects
        .filter(active_licence_q(timezone.now().date(), prefix="license__"))  # strict, same as the Item Pivot default
        .annotate(norm=norm)
        .values_list("license_id", "license__license_number", "hs_code__hs_code", "description", "norm")
    )


def preview_change(*, upsert: PivotCategoryRule | None = None, delete_id: int | None = None,
                   reorder: tuple[str, int, list[int]] | None = None) -> dict:
    current, proposed = rule_sets(upsert=upsert, delete_id=delete_id, reorder=reorder)
    groups = defaultdict(lambda: {"licences": {}, "lines": 0})  # (hsn, text, norm) -> holders
    scanned_lines, scanned_licences = 0, set()
    for licence_id, number, hsn, description, norm in pivot_lines().iterator():
        scanned_lines += 1
        scanned_licences.add(licence_id)
        norm = norm or ""
        # The pivot classifies a blank description as "UNMAPPED ITEM", except for C969 where blank stays blank.
        text = (description or "").strip() if norm == "C969" else ((description or "").strip() or "UNMAPPED ITEM")
        group = groups[(hsn or "", text, norm)]
        group["lines"] += 1
        group["licences"][licence_id] = number

    moves = defaultdict(lambda: {"lines": 0, "licences": {}, "examples": []})
    moved_licences, moved_lines = set(), 0
    for (hsn, text, norm), group in groups.items():
        before = classify_product(hsn, text, norm, current)
        after = classify_product(hsn, text, norm, proposed)
        if before == after:
            continue
        move = moves[(before, after)]
        move["lines"] += group["lines"]
        move["licences"].update(group["licences"])
        move["examples"].append({"hsn": hsn, "description": text, "norm": norm, "lines": group["lines"],
                                 "licence_numbers": sorted(group["licences"].values())[:LICENCES_PER_EXAMPLE]})
        moved_lines += group["lines"]
        moved_licences.update(group["licences"])

    ordered = sorted(moves.items(), key=lambda kv: (-len(kv[1]["licences"]), -kv[1]["lines"]))
    return {
        "scanned_lines": scanned_lines,
        "scanned_licences": len(scanned_licences),
        "moved_lines": moved_lines,
        "moved_licences": len(moved_licences),
        "moved_licence_ids": sorted(moved_licences),
        "truncated": len(ordered) > MAX_MOVES,
        "moves": [
            {"from": before, "to": after, "lines": move["lines"], "licences": len(move["licences"]),
             "licence_numbers": sorted(move["licences"].values())[:LICENCES_PER_EXAMPLE * 2],
             "examples": sorted(move["examples"], key=lambda e: -e["lines"])[:EXAMPLES_PER_MOVE]}
            for (before, after), move in ordered[:MAX_MOVES]
        ],
    }
