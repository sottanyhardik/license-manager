"""Resolve BOE and allotment attribution in the source's confirmed norm."""
from collections import defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError

from apps.core.constants import DEBIT
from apps.core.mds_write import MasterServiceUnavailable, register_generated_item_name
from apps.core.models import ItemNameChildMembership, ItemNameModel, ItemNameNormMembership
from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.item_group_attribution import Attribution, _allotment_targets, _document_targets
from apps.license.services.product_intelligence.description_mapping import norm_hsn
from apps.license.services.product_intelligence.import_item_approval import _current_links, decisions_for, lock_identities


def _assigned(membership):
    return Attribution(child_id=membership.product_id, child_membership_id=membership.pk)


def _active(membership):
    return membership.is_active and membership.product.is_active and not membership.product.is_tombstone


def _explicit_child(scope_id, membership_id, target_ids, memberships, by_scope, scoped_products):
    if membership_id:
        member = memberships.get(membership_id)
        if not member or member.norm_parent_id != scope_id or any(pk != member.product_id for pk in target_ids):
            return Attribution(exception="conflicting_child_relationship")
        return _assigned(member)

    targets = target_ids & scoped_products
    matches = [by_scope[scope_id][pk] for pk in targets if pk in by_scope[scope_id]]
    if len(matches) > 1 or len(matches) != len(targets):
        return Attribution(exception="conflicting_child_relationship")
    return _assigned(matches[0]) if matches else None


def _new_membership(scope, name, candidates):
    if not candidates:
        candidates = list(ItemNameModel.objects.filter(normalized_name=ItemNameModel.normalize_name(name))[:2])
    if len(candidates) > 1:
        return Attribution(exception="ambiguous_boe_product_mapping")
    product = candidates[0] if candidates else None
    if product and (not product.is_active or product.is_tombstone or product.pk == scope.parent_id):
        return Attribution(exception="inactive_child_mapping")
    try:
        with transaction.atomic():
            if product is None:
                product = ItemNameModel.objects.create(name=name.strip())
                register_generated_item_name(product)
            membership, _ = ItemNameChildMembership.objects.get_or_create(norm_parent=scope, product=product)
    except MasterServiceUnavailable:
        return Attribution(exception="mds_child_unavailable")
    except ValidationError:
        return Attribution(exception="mds_child_rejected")
    except IntegrityError:
        return Attribution(exception="conflicting_boe_product_name")
    return _assigned(membership) if _active(membership) else Attribution(exception="inactive_child_mapping")


def load_norm_attributions(boe_rows, allotment_rows, *, create=False):
    from apps.allotment.models import AllotmentItems
    from apps.bill_of_entry.models import RowDetails
    from apps.reconciliation.models import BOEAllotmentAllocation

    boes = list(RowDetails.objects.filter(
        pk__in=[row.pk for row in boe_rows], bill_of_entry__isnull=False, transaction_type=DEBIT,
    ).filter(
        Q(sr_number__confirmed_norm_parent__isnull=False) | Q(child_membership__isnull=False),
    ).values_list(
        "pk", "sr_number_id", "sr_number__confirmed_norm_parent_id", "bill_of_entry_id",
        "bill_of_entry__product_name", "bill_of_entry__planning_target_item_id",
        "attributed_sub_item_id", "child_membership_id", "sr_number__hs_code__hs_code",
        "sub_item_attribution_exception",
    ))
    allotments = AllotmentItems.objects.filter(pk__in=[row.pk for row in allotment_rows]).filter(
        Q(item__confirmed_norm_parent__isnull=False) | Q(child_membership__isnull=False),
    )
    allotment_scopes = dict(allotments.values_list("pk", "item__confirmed_norm_parent_id"))
    if not boes and not allotment_scopes:
        return {}

    document_sources = list(RowDetails.objects.filter(
        bill_of_entry_id__in={row[3] for row in boes}, transaction_type=DEBIT,
    ).order_by().values_list("bill_of_entry_id", "sr_number__confirmed_norm_parent_id", "sr_number_id").distinct())
    scopes = ItemNameNormMembership.objects.filter(
        pk__in={row[2] for row in boes} | set(allotment_scopes.values()),
    ).select_related("parent", "norm").order_by("pk")
    if create:
        # All saves lock the source memberships in the same order. A child
        # catalogue write cannot create the same product membership twice.
        scopes = scopes.select_for_update(no_key=True, of=("self",))
    scopes = {scope.pk: scope for scope in scopes}
    source_states = list(LicenseImportItemsModel.objects.filter(
        Q(pk__in={row[2] for row in document_sources}) | Q(allotment_details__pk__in=allotment_scopes),
    ).order_by().distinct().values_list("pk", "license_id", "confirmed_norm_parent_id", "mapping_reapproval_required"))
    recorded_norms = defaultdict(set)
    for licence_id, norm_id in LicenseExportItemModel.objects.filter(
        license_id__in={state[1] for state in source_states}, norm_class_id__isnull=False,
    ).order_by().values_list("license_id", "norm_class_id"):
        recorded_norms[licence_id].add(norm_id)
    current_links = _current_links(source_id for source_id, *_ in source_states)
    verified_sources = {
        source_id: scope_id for source_id, licence_id, scope_id, reapproval in source_states
        if not reapproval and (scope := scopes.get(scope_id))
        and current_links.get(source_id) == [scope.parent_id]
        and (not recorded_norms[licence_id] or scope.norm_id in recorded_norms[licence_id])
    }

    memberships = ItemNameChildMembership.objects.filter(norm_parent_id__in=scopes).select_related("product")
    memberships = {member.pk: member for member in memberships}
    by_scope = defaultdict(dict)
    for member in memberships.values():
        by_scope[member.norm_parent_id][member.product_id] = member
    grouped = {scope_id for scope_id, children in by_scope.items()
               if any(not child.product.is_tombstone for child in children.values())}

    boe_targets = _document_targets("boe", {row[3] for row in boes})
    document_scopes = defaultdict(set)
    for document_id, scope_id, source_id in document_sources:
        document_scopes[document_id].add(scope_id if verified_sources.get(source_id) == scope_id else None)

    linked = defaultdict(list)
    allocations = BOEAllotmentAllocation.objects.filter(
        row_details_id__in=[row[0] for row in boes], is_current=True,
        status=BOEAllotmentAllocation.STATUS_ACTIVE,
    ).values_list("row_details_id", "allotment_item_id")
    for boe_id, allotment_id in allocations:
        linked[boe_id].append(allotment_id)
    all_allotment_ids = set(allotment_scopes) | {pk for ids in linked.values() for pk in ids}
    allotment_values = {
        row[0]: row for row in AllotmentItems.objects.filter(pk__in=all_allotment_ids).values_list(
            "pk", "item_id", "planning_target_item_id", "plan_line__item_name_id",
            "plan_line__import_item_id", "allotment_id", "allotment__planning_target_item_id",
            "item__license_id", "plan_line__import_item__license_id", "plan_line__allocation_provenance",
            "child_membership_id", "plan_line__child_membership_id", "plan_line__norm_parent_id",
            "planning_sion_key",
        )
    }
    allotment_targets = _document_targets("allotment", {row[5] for row in allotment_values.values()})
    approval_identity = {(name, norm_hsn(hsn)) for _, _, scope_id, _, name, _, _, _, hsn, _ in boes
                         if name and scope_id in grouped}
    approvals = decisions_for(approval_identity)
    target_ids = set(boe_targets.values()) | set(allotment_targets.values())
    target_ids.update(pk for row in boes for pk in row[5:7])
    target_ids.update(pk for row in allotment_values.values() for pk in (row[2], row[3], row[6]))
    target_ids.update(approval.item_id for approval in approvals.values())
    scoped_products = (
        set(ItemNameChildMembership.objects.filter(product_id__in=target_ids).values_list("product_id", flat=True))
        | set(ItemNameModel.objects.filter(pk__in=target_ids, parent__isnull=False).values_list("pk", flat=True))
    )

    def resolve_allotment(values, scope_id):
        if scope_id not in scopes or verified_sources.get(values[1]) != scope_id:
            return Attribution(exception="unverified_parent")
        parent_id = scopes[scope_id].parent_id
        direct, document_target = _allotment_targets(values[:10], allotment_targets)
        membership_id, plan_membership_id, plan_scope_id, recorded_norm_code = values[10:]
        if recorded_norm_code and recorded_norm_code != scopes[scope_id].norm.norm_class:
            return Attribution(exception="conflicting_child_relationship")
        if plan_scope_id is not None and (plan_scope_id != scope_id or values[1] != values[4]):
            return Attribution(exception="conflicting_child_relationship")
        if not membership_id and values[1] == values[4] and plan_scope_id == scope_id:
            membership_id = plan_membership_id
        if not membership_id:
            direct.discard(parent_id)
        return (
            _explicit_child(scope_id, membership_id, direct, memberships, by_scope, scoped_products)
            or _explicit_child(scope_id, None, {document_target} - {parent_id}, memberships, by_scope, scoped_products)
            or Attribution(exception="unattributed_allotment" if scope_id in grouped else "")
        )

    result = {
        ("ALLOTMENT", pk): resolve_allotment(allotment_values[pk], scope_id)
        for pk, scope_id in allotment_scopes.items() if pk in allotment_values
    }
    keys = {ItemNameModel.normalize_name(row[4]) for row in boes if row[4] and row[2] in grouped}
    if create:
        lock_identities((f"generated-product:{key}", "") for key in keys if key)
    products_by_name = defaultdict(list)
    for item in ItemNameModel.objects.filter(normalized_name__in=keys):
        products_by_name[item.normalized_name].append(item)
    writes = {}

    for pk, source_id, scope_id, document_id, product, header_target, saved_product, saved_member, hsn, saved_error in boes:
        key = "BOE", pk
        scope = scopes.get(scope_id)
        if not scope or verified_sources.get(source_id) != scope_id:
            result[key] = Attribution(exception="unverified_parent")
            continue
        # An allotment may explicitly specify a child only for this exact source.
        ledger = set()
        for allotment_id in linked[pk]:
            values = allotment_values.get(allotment_id)
            if values and values[1] == source_id:
                decision = resolve_allotment(values, scope_id)
                if decision.child_membership_id or decision.exception == "conflicting_child_relationship":
                    ledger.add(decision)
        resolved = _explicit_child(
            scope_id, saved_member, {saved_product} - ({None} if saved_member else {None, scope.parent_id}),
            memberships, by_scope, scoped_products,
        )
        if not resolved:
            resolved = (
                Attribution(exception="conflicting_child_relationship") if len(ledger) > 1 else
                next(iter(ledger), None)
            )
        if not resolved:
            resolved = _explicit_child(
                scope_id, None, {boe_targets.get(document_id, header_target)} - {scope.parent_id},
                memberships, by_scope, scoped_products,
            )
        if resolved or scope_id not in grouped:
            result[key] = resolved or Attribution()
            continue
        if not (scope.is_active and scope.norm.is_active and scope.parent.is_active and not scope.parent.is_tombstone):
            result[key] = Attribution(exception="inactive_norm_parent")
            continue

        product = product or ""
        approval = approvals.get((product, norm_hsn(hsn)))
        if approval and len(approval.approved_item_ids) != 1:
            result[key] = Attribution(exception="ambiguous_boe_product_mapping" if approval.item_id else "cleared_boe_product_mapping")
            continue
        mapped = by_scope[scope_id].get(approval.item_id) if approval else None
        if mapped:
            result[key] = _assigned(mapped) if _active(mapped) else Attribution(exception="inactive_child_mapping")
            continue

        product_key = ItemNameModel.normalize_name(product)
        approved_product = approval.item if approval and approval.item_id != scope.parent_id else None
        candidates = [approved_product] if approved_product else products_by_name[product_key]
        exact = [child for item in candidates if (child := by_scope[scope_id].get(item.pk))]
        if product_key and product_key == ItemNameModel.normalize_name(scope.parent.name):
            # The group head is itself a member (usually the heaviest): carried by the parent, no exception. Checked before
            # the shared-document test: no child is chosen, so other licences on the same BOE cannot make it ambiguous.
            result[key] = Attribution()
        elif document_scopes[document_id] != {scope_id}:
            result[key] = Attribution(exception="ambiguous_boe_product_source")
        elif not product_key:
            result[key] = Attribution(exception="missing_boe_product")
        elif len(exact) > 1:
            result[key] = Attribution(exception="ambiguous_boe_product_mapping")
        elif exact:
            result[key] = _assigned(exact[0]) if _active(exact[0]) else Attribution(exception="inactive_child_mapping")
        elif create:
            write_key = scope_id, approved_product.pk if approved_product else product_key
            if write_key not in writes:
                writes[write_key] = _new_membership(scope, product, candidates)
            result[key] = writes[write_key]
        else:
            result[key] = Attribution(exception=saved_error or "unattributed_boe_product", pending_product=product)
    return result
