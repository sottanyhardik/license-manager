"""Planning-group labels for the Item Pivot.

A planning group is a parent item plus its active child members in one SION (``ItemNameNormMembership`` /
``ItemNameChildMembership``). The label is a classification / column header only: it is never an item name and
never replaces CHEESE / CREAM / BUTTER.
"""
import logging
from collections import defaultdict

from django.db.models import Count, Max

from apps.core.models import ItemNameChildMembership, ItemNameNormMembership
from apps.license.models import SionPlanningRule

logger = logging.getLogger(__name__)


def group_labels(sion_ids) -> dict:
    """{(sion_id, item_name_id): {"planning_group_id", "planning_group_name"}} for parents and active children."""
    sion_ids = {s for s in sion_ids if s}
    if not sion_ids:
        return {}
    children = defaultdict(list)  # norm_parent id -> [(child id, child name)]
    for norm_parent_id, product_id, name in ItemNameChildMembership.objects.filter(
        is_active=True, norm_parent__is_active=True, norm_parent__norm_id__in=sion_ids,
    ).values_list("norm_parent_id", "product_id", "product__name"):
        children[norm_parent_id].append((product_id, name))
    groups = ItemNameNormMembership.objects.filter(
        is_active=True, norm_id__in=sion_ids, pk__in=list(children),
    ).select_related("parent").order_by("pk")
    rule_names = {}
    for sion_id, item_id, name in SionPlanningRule.objects.filter(
        is_active=True, sion_id__in=sion_ids, import_item__isnull=False,
    ).order_by("-id").values_list("sion_id", "import_item_id", "name"):
        rule_names[(sion_id, item_id)] = name  # lowest id wins (iterated last)
    out, seen_children, ambiguous = {}, {}, set()
    for group in groups:
        label = rule_names.get((group.norm_id, group.parent_id)) or " ".join(
            [group.parent.name, *sorted(n for _, n in children[group.pk])]) + " GROUP"
        info = {"planning_group_id": group.pk, "planning_group_name": label}
        out[(group.norm_id, group.parent_id)] = info
        for child_id, _ in children[group.pk]:
            key = (group.norm_id, child_id)
            if key in seen_children:
                ambiguous.add(key)
            seen_children[key] = info
    for key in ambiguous:
        seen_children.pop(key, None)
    if ambiguous:
        logger.warning("Planning group labels: %d item(s) are members of several groups in one SION; left unlabelled", len(ambiguous))
    for key, info in seen_children.items():
        out.setdefault(key, info)
    _add_rule_groups(out, sion_ids, {(g.norm_id, g.parent_id): [c for c, _ in children[g.pk]] for g in groups})
    return out


def _rule_claims(sion_ids, members_of):
    """{(sion, item): {(rule id, rule name)}} for every rule that plans more than one canonical item."""
    claimed = defaultdict(set)
    rules = SionPlanningRule.objects.filter(is_active=True, sion_id__in=sion_ids).prefetch_related("unit_value_rows", "percentage_rows")
    for rule in rules:
        items = {row.import_item_id for row in rule.unit_value_rows.all()} | {row.import_item_id for row in rule.percentage_rows.all()}
        if rule.import_item_id:
            items.add(rule.import_item_id)
        items.discard(None)
        for item_id in list(items):
            items.update(members_of.get((rule.sion_id, item_id), ()))
        if len(items) > 1:
            for item_id in items:
                claimed[(rule.sion_id, item_id)].add((rule.pk, rule.name))
    return claimed


def _add_rule_groups(out, sion_ids, members_of):
    """A rule that plans several canonical items (unit-value / percentage rows, or its item plus group members)
    is a group named by the rule name, e.g. RUTILE over RUTILE + RUTILE 3.5. The rule name wins over the derived
    membership label; an item claimed by two such rules in one SION keeps its membership label (or none)."""
    for key, owners in _rule_claims(sion_ids, members_of).items():
        if len(owners) == 1:
            rule_id, name = next(iter(owners))
            out[key] = {"planning_group_id": rule_id, "planning_group_name": name}


def category_labels(sion_ids) -> dict:
    """{(sion_id, CATEGORY_UPPER): label} for pivot columns keyed by product category: a column whose category equals
    the name of a multi-item rule in that SION is headed by that rule name. Ambiguous names (two rules) are omitted."""
    sion_ids = {s for s in sion_ids if s}
    if not sion_ids:
        return {}
    by_name = defaultdict(set)
    for (sion_id, _item), owners in _rule_claims(sion_ids, {}).items():
        for rule_id, name in owners:
            by_name[(sion_id, name.strip().upper())].add((rule_id, name))
    return {k: {"planning_group_id": next(iter(v))[0], "planning_group_name": next(iter(v))[1]} for k, v in by_name.items() if len(v) == 1}


def membership_version() -> str:
    """Cheap cache-key fingerprint of the group membership tables."""
    parts = []
    for model in (ItemNameNormMembership, ItemNameChildMembership, SionPlanningRule):
        agg = model.objects.aggregate(n=Count("pk"), m=Max("modified_on"), i=Max("pk"))
        parts.append(f"{agg['n']}.{agg['i']}.{agg['m'].timestamp() if agg['m'] else 0}")
    return "-".join(parts)
