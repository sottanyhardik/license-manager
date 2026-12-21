"""Shared-pool resolution for planning item groups.

A product that is an active child of a norm-parent membership (``ItemNameChildMembership``) consumes the
parent's planning row for licences on that norm: the group is one pool. Norm-scoped, so a product that is a
group child under E132 is untouched on any other norm. Ambiguous (several parents) children are left as-is.
"""
from collections import defaultdict

from apps.core.models import ItemNameChildMembership


def group_parent_map(license_id) -> dict[int, int]:
    """{child product id: pool parent id} for the norms recorded on the licence."""
    from apps.license.models import LicenseExportItemModel

    norm_ids = set(
        LicenseExportItemModel.objects.filter(license_id=license_id, norm_class_id__isnull=False)
        .values_list("norm_class_id", flat=True)
    )
    if not norm_ids:
        return {}
    parents = defaultdict(set)
    for product_id, parent_id in ItemNameChildMembership.objects.filter(
        is_active=True, norm_parent__is_active=True, norm_parent__norm_id__in=norm_ids,
        norm_parent__parent__is_active=True, norm_parent__parent__is_tombstone=False,
        product__is_active=True, product__is_tombstone=False,
    ).values_list("product_id", "norm_parent__parent_id"):
        parents[product_id].add(parent_id)
    from apps.license.models import LicenseItemPlan

    # A child that already has its own active plan row on this licence keeps its own usage (no re-keying).
    own_rows = set(LicenseItemPlan.objects.filter(
        license_id=license_id, is_active=True, is_deleted=False, item_name_id__in=list(parents),
    ).values_list("item_name_id", flat=True))
    return {child: next(iter(ids)) for child, ids in parents.items() if len(ids) == 1 and child not in own_rows}
