"""E132 rule invariants, checked by meaning rather than by rule id (owner clarification, increment 17).

Rule ids are database keys, so "Rule 80 / 69 / 81" in the directive cannot be a code constant: the local DB has the
split as id 58, standalone PKO as 69 and standalone CHEESE as 39, and production may number them differently.
The invariant is semantic:
  1. exactly one ACTIVE SPLIT_BY_PERCENT "VEG OIL" rule, with rows PALM KERNEL OIL 40% and CHEESE 60% (sum 100);
  2. ACTIVE standalone PALM KERNEL OIL and CHEESE rules exist, each a single-item rule (no strategy, no percentage rows,
     one import item, not in the split rule's group);
  3. the three rules never match the same line, so the split's 40/60 percentages are never mixed with an independent rule.
     Checked two ways: against REAL import lines (a violation) and against hypothetical probe lines (a warning: the
     expressions overlap structurally even if no real line hits it yet).
Read-only. `check_rule_invariants` returns (violations, warnings); both empty means the invariants hold.
"""
from __future__ import annotations

from decimal import Decimal
from itertools import product

SPLIT_NAME = "VEG OIL"
SPLIT_SHARES = {"PALM KERNEL OIL": Decimal("40.00"), "CHEESE": Decimal("60.00")}
SPLIT_STRATEGY = "SPLIT_BY_PERCENT"

# Probe lines: HSN x description. Any line matched by two of the three rules is a violation.
_HSN = ("04069000", "04061000", "15132110", "15132900", "15179090", "21069099", "")
_DESC = ("", "CHEESE", "PROCESSED CHEESE 0406", "PALM KERNEL OIL", "VEGETABLE OIL 1513", "VEG OIL 1513 0406",
         "CHEESE 1513", "DAIRY MIX 0406 1513", "RBD PALMOLEIN OIL", "BUTTER OIL 0406")


def _active_rules(norm_class: str):
    from apps.license.models import SionPlanningRule
    return list(SionPlanningRule.objects.filter(sion__norm_class=norm_class, is_active=True)
                .select_related("import_item").prefetch_related("percentage_rows__import_item"))


def _name(obj) -> str:
    return (getattr(obj, "name", "") or "").strip().upper()


def check_rule_invariants(norm_class: str = "E132") -> tuple[list[str], list[str]]:
    from apps.license.services.sion_rule_engine import evaluate_expression

    rules = _active_rules(norm_class)
    problems: list[str] = []
    warnings: list[str] = []

    splits = [r for r in rules if r.strategy == SPLIT_STRATEGY and _name(r) == SPLIT_NAME]
    if len(splits) != 1:
        return ([f"{norm_class}: expected exactly one active {SPLIT_STRATEGY} '{SPLIT_NAME}' rule, found {len(splits)} "
                 f"(ids {[r.pk for r in splits]})"], warnings)
    split = splits[0]

    rows = {_name(row.import_item): Decimal(str(row.percentage)) for row in split.percentage_rows.all()}
    if rows != SPLIT_SHARES or len(split.percentage_rows.all()) != len(SPLIT_SHARES):
        problems.append(f"rule {split.pk} '{SPLIT_NAME}': percentage rows are {rows}, expected {SPLIT_SHARES}")
    if sum(rows.values(), Decimal("0")) != Decimal("100.00"):
        problems.append(f"rule {split.pk}: percentages sum to {sum(rows.values(), Decimal('0'))}, not 100")

    standalone = {}
    for item_name in SPLIT_SHARES:
        found = [r for r in rules if r.pk != split.pk and r.import_item_id and _name(r.import_item) == item_name
                 and not r.strategy and not r.percentage_rows.all()]
        if len(found) != 1:
            problems.append(f"expected exactly one active standalone single-item '{item_name}' rule, found {len(found)} "
                            f"(ids {[r.pk for r in found]})")
            continue
        standalone[item_name] = found[0]
        if split.rule_group_id and found[0].rule_group_id == split.rule_group_id:
            problems.append(f"standalone '{item_name}' rule {found[0].pk} shares rule group {split.rule_group_id} with the split")

    trio = [("split", split)] + [(k.lower().replace(" ", "_"), v) for k, v in standalone.items()]

    def matches(ctx):
        return [f"{label}({r.pk})" for label, r in trio if evaluate_expression(r.expression, ctx)]

    # (a) REAL lines: any line claimed by two of the three rules is a violation.
    real = _real_overlaps(norm_class, matches)
    for pk, lic, hsn, desc, hits in real[:20]:
        problems.append(f"real import line {pk} (licence {lic}, HSN {hsn!r}, {desc!r}) matches {hits}")
    if len(real) > 20:
        problems.append(f"... and {len(real) - 20} more real overlapping lines ({len(real)} in total)")

    # (b) hypothetical probes: structural overlap that no real line hits yet is only a warning.
    seen = 0
    for hsn, desc in product(_HSN, _DESC):
        ctx = {"hs_code": hsn, "description": desc, "item_key": "", "unit": "kg"}
        try:
            hits = matches(ctx)
        except Exception as exc:  # an expression the engine cannot evaluate is itself a finding
            problems.append(f"could not evaluate rule expressions for HSN={hsn!r} description={desc!r}: {exc}")
            break
        if len(hits) > 1 and seen < 5:
            seen += 1
            warnings.append(f"probe HSN={hsn!r} description={desc!r} would match {hits}")
    return problems, warnings


def _real_overlaps(norm_class, matches):
    from apps.license.models import LicenseImportItemsModel

    out = []
    qs = (LicenseImportItemsModel.objects.filter(license__export_license__norm_class__norm_class=norm_class)
          .select_related("hs_code", "license").distinct())
    for item in qs.iterator():
        ctx = {"hs_code": item.hs_code.hs_code if item.hs_code_id else "", "description": item.description or "",
               "item_key": "", "unit": item.unit or "kg"}
        hits = matches(ctx)
        if len(hits) > 1:
            out.append((item.pk, item.license.license_number, ctx["hs_code"], ctx["description"][:60], hits))
    return out
