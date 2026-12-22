"""Plan All step: link unlinked import items to the Item Name of the active planning rule that matches them.

Owner decision 2026-12-22 (docs/decisions/2026-12-22-rule-driven-auto-mapping-in-plan-all.md): no manual approval is
needed when a planning rule matches. Writes go through ``import_item_approval.approve`` (source PLANNING_RULE) so
versions, MappingChange and audit are reused. An identity (description + HSN) is only written when every matching record
is unlinked or already on the target, so an existing link, approval or override is never changed (a differing link is overridden by the rule match; protected rows are skipped).
"""
import logging
from collections import Counter
from decimal import Decimal

from apps.core.models import ItemNameModel
from apps.license.models import LicenseImportItemsModel, SionPlanningRule
from apps.license.models.description_mapping import ImportItemMappingApproval as A
from apps.license.services.product_intelligence import description_mapping as dm, import_item_approval as ia
from apps.license.services.sion_rule_engine import _item_context, evaluate_expression

logger = logging.getLogger(__name__)


def _matching_rule(rules, item):
    # shortcut: balance-based rule conditions see 0 here, upgrade if a mapping rule needs the licence balance.
    context = _item_context(item, Decimal("0"))
    return next((rule for rule in rules if str(item.unit).casefold() == str(rule.unit).casefold()
                 and evaluate_expression(rule.expression, context)), None)


def _map_identity(description, hsn, item_id, user) -> str:
    """Link one (description, HSN) identity; returns the counter name. Human approvals/overrides are never changed."""
    records = ia.records_for(description, hsn)
    links = ia._current_links(r.pk for r in records)
    current = {r.pk: links.get(r.pk, []) for r in records}
    if records and all(c == [item_id] for c in current.values()):
        return "already_mapped"
    existing = ia.decisions_for({(description, hsn)}, active_only=False).get((description, hsn))
    if existing is not None and existing.is_active and existing.source != A.PLANNING_RULE:
        return "conflicts"  # a human decided this identity
    todo = [r for r in records if current[r.pk] != [item_id]]
    items = list(ItemNameModel.objects.prefetch_related("norms").select_related("sion_norm_class").filter(pk=item_id, is_active=True))
    if not items:
        return "errors"
    legit, chapters = dm._legit_sions(items), dm._chapters([item_id], [r.pk for r in todo])
    sions = dm._licence_sions(r.license_id for r in todo)
    if any(dm._conflict(r, items, legit, chapters, sions)[0] for r in todo):
        return "conflicts"  # SION / HSN-chapter conflict: approve() would store an approval that links nothing
    try:
        ia.approve(description=description, hsn=hsn, item_id=item_id, user=user, source=A.PLANNING_RULE,
                   expected_version=existing.version if existing else 0)
    except (ia.ApprovalConcurrencyError, ia.MatchValidationError):
        return "conflicts"
    return "overridden" if any(current[r.pk] for r in todo) else "mapped"


def map_licence_by_rules(license_id: int, user=None) -> Counter:
    """Counters: evaluated, matched, mapped, already_mapped, overridden, conflicts, unmatched, multi_target."""
    counts = Counter()
    items = list(LicenseImportItemsModel.objects.filter(license_id=license_id).select_related("hs_code")
                 .prefetch_related("items").order_by("pk"))
    sion_ids = set(LicenseImportItemsModel.objects.filter(license_id=license_id)
                   .values_list("license__export_license__norm_class_id", flat=True)) - {None}
    rules = list(SionPlanningRule.objects.filter(sion_id__in=sion_ids, is_active=True).order_by("priority", "pk"))
    protected = ia.protected_import_item_ids(i.pk for i in items)
    targets = {}
    for item in items:
        counts["evaluated"] += 1
        if item.pk in protected or not (item.description or "").strip():
            continue
        rule = _matching_rule(rules, item)
        if rule is None:
            counts["unmatched"] += 1
        elif rule.import_item_id is None:
            counts["multi_target"] += 1  # split / group rule: the target depends on the price band, left to the owner
        else:
            counts["matched"] += 1
            targets.setdefault((item.description, ia.clean_hsn(item.hs_code.hs_code if item.hs_code_id else "")), set()).add(rule.import_item_id)
    for (description, hsn), item_ids in targets.items():
        if len(item_ids) > 1:
            counts["conflicts"] += 1  # competing rules give different targets for the same identity
            continue
        try:
            counts[_map_identity(description, hsn, next(iter(item_ids)), user)] += 1
        except Exception:  # noqa: BLE001 - one identity must never stop the licence from being planned
            logger.exception("rule_auto_mapping_failed license=%s hsn=%s", license_id, hsn)
            counts["errors"] += 1
    return counts
