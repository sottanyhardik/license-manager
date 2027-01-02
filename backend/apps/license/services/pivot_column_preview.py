"""What-if preview of a column-order change: how the Item Pivot's columns would be laid out.

Column order never changes which column a DFIA's line is classified into, so no DFIA "moves".
What changes is the left-to-right order of the columns (and of the norm blocks). The preview classifies the
lines of the DFIAs the Item Pivot shows by default under the live rules, keeps the columns that actually
appear, and sorts them under the current and the proposed column order, as the pivot does. Nothing is written.
"""
from __future__ import annotations

from collections import defaultdict

from apps.license.models import PivotNormColumns
from apps.license.services.pivot_rule_defaults import default_column_order
from apps.license.services.pivot_rule_engine import pivot_category_sort_key, with_planning_order
from apps.license.services.pivot_rule_preview import pivot_lines
from apps.license.services.product_classification import classify_product

UNCLASSIFIED = "Unclassified"


def column_sets(*, upsert: PivotNormColumns | None = None, positions: dict[int, int] | None = None):
    """(current, proposed) column configs as (norm, position, categories) rows.

    ``upsert`` is an unsaved/edited row (new when it has no pk); ``positions`` maps row id -> new block position."""
    saved = list(PivotNormColumns.objects.all())
    if not saved:  # the engine's own fallback while the table is empty
        rows = with_planning_order(default_column_order())
        return rows, rows

    def row(r, position=None):
        return (r.norm_scope, r.position if position is None else position, tuple(r.categories))

    current = tuple(row(r) for r in saved)
    kept = [row(r, (positions or {}).get(r.pk)) for r in saved if not (upsert is not None and upsert.pk == r.pk)]
    if upsert is not None:
        kept.append(row(upsert))
    return with_planning_order(current), with_planning_order(kept)  # the planning rules lead, as in the live pivot


def _layout(columns, present: dict[str, set]):
    """Per norm: its present columns in display order, under ``columns``."""
    return {
        norm: [c or UNCLASSIFIED for c in sorted(cats, key=lambda c: (pivot_category_sort_key(c, norm, columns), c or "ZZZ_UNCLASSIFIED"))]
        for norm, cats in present.items()
    }


def preview_columns(*, upsert: PivotNormColumns | None = None, positions: dict[int, int] | None = None) -> dict:
    current, proposed = column_sets(upsert=upsert, positions=positions)
    cache, present, licences = {}, defaultdict(set), set()
    for licence_id, _number, hsn, description, norm in pivot_lines().iterator():
        licences.add(licence_id)
        norm = (norm or "").strip().upper()
        text = (description or "").strip() if norm == "C969" else ((description or "").strip() or "UNMAPPED ITEM")
        key = (hsn or "", text, norm)
        if key not in cache:
            cache[key] = classify_product(*key)
        present[norm].add(cache[key])

    before, after = _layout(current, present), _layout(proposed, present)

    def norm_order(columns):
        """Norm blocks left to right: configured blocks by position, then unconfigured norms alphabetically."""
        return sorted(present, key=lambda n: (pivot_category_sort_key("", n, columns)[0], n))

    norms = []
    for norm in sorted(present):
        moved = [c for i, c in enumerate(after[norm]) if before[norm][i] != c]  # same columns, so same length
        if moved:
            norms.append({"norm": norm or "No norm", "before": before[norm], "after": after[norm], "moved": moved})
    order_before, order_after = norm_order(current), norm_order(proposed)
    return {
        "changed": bool(norms) or order_before != order_after,
        "moved_columns": sum(len(n["moved"]) for n in norms),
        "scanned_licences": len(licences),
        "norms": norms,
        "norm_order_before": [n or "No norm" for n in order_before],
        "norm_order_after": [n or "No norm" for n in order_after],
    }
