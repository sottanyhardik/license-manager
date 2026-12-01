"""Configured Planning children keyed by their exact licence import source."""

from collections import defaultdict

from apps.core.models import ItemNameModel
from apps.license.services.item_group_attribution import load_parent_ids


def verified_norm_source_ids(sources):
    """Use the same effective norm mapping verification as Item Pivot."""
    from apps.license.services.item_pivot_mapping_identity import load_source_identities

    confirmed = [source for source in sources if source.confirmed_norm_parent_id]
    if not confirmed:
        return set()
    identities = load_source_identities(confirmed, scoped_names={}).sources
    return {source_id for source_id, identity in identities.items() if identity.unique}


def configured_planning_children(sources):
    sources = list(sources)
    if not sources:
        return {}
    from apps.core.models import ItemNameChildMembership

    norm_parents = {
        source.pk: source.confirmed_norm_parent_id
        for source in sources if source.confirmed_norm_parent_id
    }
    norm_children = defaultdict(list)
    verified_sources = verified_norm_source_ids(sources) if norm_parents else set()
    if verified_sources:
        verified_parents = {norm_parents[pk] for pk in verified_sources}
        memberships = ItemNameChildMembership.objects.filter(
            norm_parent_id__in=verified_parents,
            is_active=True,
            norm_parent__is_active=True,
            norm_parent__norm__is_active=True,
            norm_parent__parent__is_active=True,
            norm_parent__parent__is_tombstone=False,
            product__is_active=True,
            product__is_tombstone=False,
        ).order_by("product__name", "pk").values(
            "id", "product_id", "product__name", "norm_parent_id",
            "norm_parent__parent_id", "norm_parent__parent__name", "norm_parent__norm__norm_class",
        )
        for membership in memberships:
            norm_children[membership["norm_parent_id"]].append({
                "id": membership["product_id"],
                "name": membership["product__name"],
                "parent_id": membership["norm_parent__parent_id"],
                "parent_name": membership["norm_parent__parent__name"],
                "norm_parent_id": membership["norm_parent_id"],
                "norm_code": membership["norm_parent__norm__norm_class"],
                "child_membership_id": membership["id"],
            })

    configured = {
        source_id: norm_children[parent_id]
        for source_id, parent_id in norm_parents.items()
        if parent_id in norm_children and source_id in verified_sources
    }
    legacy_sources = [source for source in sources if source.pk not in norm_parents]
    if not legacy_sources:
        return configured

    # Verified parents always have the corresponding current source link.
    # Screen out unrelated catalogue groups before resolving approval history.
    current_children = ItemNameModel.objects.filter(
        parent__license_import_item__pk__in=[source.pk for source in legacy_sources],
        is_active=True,
        is_tombstone=False,
    ).order_by("name", "pk").values("id", "name", "parent_id").distinct()
    children = defaultdict(list)
    for child in current_children:
        children[child["parent_id"]].append(child)
    if children:
        configured.update({
            source_id: children[parent_id]
            for source_id, parent_id in load_parent_ids(legacy_sources).items()
            if parent_id in children
        })
    return configured


def current_norm_child_ids_for_plans(plan_lines):
    """Return currently verified child memberships for exact existing plan lines."""
    sources = {
        plan.import_item_id: plan.import_item
        for plan in plan_lines if plan.import_item.confirmed_norm_parent_id
    }
    configured = configured_planning_children(sources.values())
    memberships = {
        (source_id, child["id"]): child["child_membership_id"]
        for source_id, children in configured.items()
        for child in children
    }
    result = {}
    for plan in plan_lines:
        child_id = memberships.get((plan.import_item_id, plan.item_name_id))
        if (
            child_id and plan.child_membership_id in (None, child_id)
            and not (plan.allocation_provenance or {}).get("item_name_review")
        ):
            result[plan.pk] = child_id
    return result


MANUAL_NORM_PLANNING_MESSAGE = "Use manual Planning to update this licence's norm-scoped sub-item allocations."


def manual_norm_planning_license_ids(license_ids):
    """Identify licences where a licence-wide rule replacement would affect manual planning."""
    from apps.license.models import LicenseImportItemsModel, LicenseItemPlan

    license_ids = set(license_ids)
    configured = LicenseImportItemsModel.objects.filter(
        license_id__in=license_ids,
        confirmed_norm_parent__is_active=True,
        confirmed_norm_parent__parent__is_active=True,
        confirmed_norm_parent__parent__is_tombstone=False,
        confirmed_norm_parent__child_memberships__is_active=True,
        confirmed_norm_parent__child_memberships__product__is_active=True,
        confirmed_norm_parent__child_memberships__product__is_tombstone=False,
    ).order_by().values_list("license_id", flat=True)
    history = LicenseItemPlan.objects.filter(
        import_item__license_id__in=license_ids, norm_parent__isnull=False,
    ).order_by().values_list("import_item__license_id", flat=True)
    return set(configured) | set(history)
