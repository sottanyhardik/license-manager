"""Scope reviewed child retirement to its exact norm-parent membership."""

from hashlib import sha256
from json import dumps

from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError

from apps.core.cache_utils import invalidate_item_pivot_on_commit
from apps.core.models import ItemNameChildMembership
from apps.license.models import LicenseImportItemsModel, LicenseItemPlan, ProductIntelAuditEvent
from apps.license.services.product_intelligence.import_item_approval import lock_licences


def _dependencies(child):
    parent = child.norm_parent
    open_plans = list(
        LicenseItemPlan.objects.filter(
            child_membership=child, is_active=True, is_cancelled=False, is_deleted=False,
        ).values_list("pk", "import_item_id", "license_id").order_by("pk")
    )
    independent = LicenseImportItemsModel.objects.filter(items=child.product).filter(
        Q(confirmed_norm_parent__norm_id=parent.norm_id)
        | Q(confirmed_norm_parent__isnull=True, license__export_license__norm_class_id=parent.norm_id),
    ).distinct().order_by("pk")
    return {
        "open_plans": open_plans,
        "independent": list(independent.values_list("pk", "license_id")),
        "boes": sorted(set(child.boe_rows.values_list("bill_of_entry_id", flat=True)) - {None}),
        "allotments": sorted(set(child.allotment_rows.values_list("allotment_id", flat=True)) - {None}),
        "ambiguous_plans": sorted(
            LicenseItemPlan.objects.filter(pk__in=[row[0] for row in open_plans])
            .exclude(import_item__confirmed_norm_parent_id=parent.pk).values_list("pk", flat=True)
        ),
    }


def _token(child, dependencies):
    return sha256(dumps([child.pk, child.is_active, child.norm_parent.is_active, dependencies], sort_keys=True).encode()).hexdigest()


def _can_map(child, deps):
    parent = child.norm_parent
    return (
        child.is_active and parent.is_active and parent.parent.is_active and not parent.parent.is_tombstone
        and not deps["independent"] and not deps["ambiguous_plans"]
    )


def preview_retirement(child):
    deps = _dependencies(child)
    return {
        "membership_id": child.pk,
        "product_id": child.product_id,
        "parent_id": child.norm_parent.parent_id,
        "norm_id": child.norm_parent.norm_id,
        "independent_mappings": len(deps["independent"]),
        "ambiguous_planning_rows": len(deps["ambiguous_plans"]),
        "open_planning_rows": len(deps["open_plans"]),
        "posted_boe_references": len(deps["boes"]),
        "posted_allotment_references": len(deps["allotments"]),
        "can_map_to_parent": _can_map(child, deps),
        "can_unmap": child.is_active,
        "preview_token": _token(child, deps),
    }


@transaction.atomic
def retire_membership(membership_id, *, choice, preview_token, user):
    if choice not in ("map_to_parent", "unmap"):
        raise ValidationError({"detail": "Review dependencies and confirm a retirement option."})
    queryset = ItemNameChildMembership.objects.select_related("norm_parent", "norm_parent__parent")
    child = queryset.get(pk=membership_id)
    deps = _dependencies(child)
    lock_licences({
        *(row[2] for row in deps["open_plans"] if row[2] is not None),
        *(row[1] for row in deps["independent"]),
    })
    child = queryset.select_for_update(of=("self", "norm_parent")).get(pk=membership_id)
    if not child.is_active or deps != _dependencies(child) or _token(child, deps) != preview_token:
        raise ValidationError({"detail": "Dependencies changed. Review the retirement preview again."})
    if choice == "map_to_parent" and not _can_map(child, deps):
        raise ValidationError({"detail": "Independent or ambiguous usage prevents mapping to the parent."})

    # An Item Name map to the shared product is an independent mapping unless
    # the source itself records this child membership. Existing source records
    # only confirm the parent. Posted links and current import maps retain their
    # identities, and bound open plans are flagged for review.
    plans = LicenseItemPlan.objects.select_for_update().filter(pk__in=[row[0] for row in deps["open_plans"]]).order_by("pk")
    plan_review = {"retired_child_membership_id": child.pk, "norm_parent_id": child.norm_parent_id, "choice": choice}
    for plan in plans:
        plan.allocation_provenance = {**(plan.allocation_provenance or {}), "item_name_review": plan_review}
        plan.modified_by = user
        plan.save(update_fields=["allocation_provenance", "modified_by", "modified_on"])

    child.is_active = False
    child.modified_by = user
    child.save(update_fields=["is_active", "modified_by", "modified_on"])
    ProductIntelAuditEvent.objects.create(
        action="norm_child_membership_retired", user=user,
        detail={**plan_review, "product_id": child.product_id, "dependencies": deps},
    )
    invalidate_item_pivot_on_commit()
