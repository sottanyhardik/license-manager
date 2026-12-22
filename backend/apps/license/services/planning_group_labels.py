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
    return out


def membership_version() -> str:
    """Cheap cache-key fingerprint of the group membership tables."""
    parts = []
    for model in (ItemNameNormMembership, ItemNameChildMembership):
        agg = model.objects.aggregate(n=Count("pk"), m=Max("modified_on"), i=Max("pk"))
        parts.append(f"{agg['n']}.{agg['i']}.{agg['m'].timestamp() if agg['m'] else 0}")
    return "-".join(parts)
