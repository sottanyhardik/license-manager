"""Attribute transactions to products within their verified licence entitlement."""
from collections import defaultdict
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.core.cache_utils import invalidate_item_pivot_on_commit
from apps.core.constants import DEBIT
from apps.core.mds_write import MasterServiceUnavailable, register_generated_item_name
from apps.core.models import ItemNameModel
from apps.license.services.item_pivot_mapping_identity import load_source_identities
from apps.license.services.product_intelligence import import_item_approval
from apps.license.services.product_intelligence.description_mapping import norm_hsn

MDS_CHILD_EXCEPTIONS = {"mds_child_unavailable", "mds_child_rejected"}


@dataclass(frozen=True)
class Attribution:
    child_id: int | None = None
    exception: str = ""
    pending_product: str = ""
    child_membership_id: int | None = None


def load_parent_ids(sources, *, identities=None):
    """Return the canonical root for each uniquely mapped import source."""
    if identities is None:
        identities = load_source_identities(sources)
    candidates = {
        pk: next(iter(names.ids)) for pk, names in identities.sources.items() if names.unique and names.ids
    }
    roots = set(ItemNameModel.objects.filter(
        pk__in=candidates.values(), parent__isnull=True, is_active=True, is_tombstone=False,
    ).values_list("pk", flat=True))
    return {pk: parent_id for pk, parent_id in candidates.items() if parent_id in roots}


def _document_targets(kind, document_ids):
    from apps.license.models import ProductIdentificationConfirmation

    return dict(
        ProductIdentificationConfirmation.objects.filter(
            kind=kind, row_id=0, document_id__in=document_ids, planning_item__isnull=False,
        ).order_by("document_id", "-pk").distinct("document_id").values_list("document_id", "planning_item_id")
    )


def _allotment_values(queryset):
    return queryset.order_by().values_list(
        "pk", "item_id", "planning_target_item_id", "plan_line__item_name_id",
        "plan_line__import_item_id", "allotment_id", "allotment__planning_target_item_id",
        "item__license_id", "plan_line__import_item__license_id", "plan_line__allocation_provenance",
    )


def _allotment_targets(values, document_targets):
    (
        _, source_id, target_id, plan_name_id, plan_source_id, document_id, header_target_id,
        licence_id, plan_licence_id, plan_provenance,
    ) = values
    plan_sources = (plan_provenance or {}).get("source_item_ids", ())
    plan_matches = source_id == plan_source_id or (
        licence_id == plan_licence_id
        and isinstance(plan_sources, (list, tuple))
        and str(source_id) in {str(pk) for pk in plan_sources}
    )
    return (
        {target_id, plan_name_id if plan_matches else None} - {None},
        document_targets.get(document_id, header_target_id),
    )


def _match_targets(target_ids, parent_id, child_parents):
    child_targets = {pk for pk in target_ids if pk in child_parents}
    matched = {pk for pk in child_targets if child_parents[pk] == parent_id}
    if len(matched) > 1 or child_targets - matched:
        return Attribution(exception="conflicting_child_relationship")
    if matched:
        return Attribution(child_id=next(iter(matched)))
    return None


def load_attributions(boe_rows, allotment_rows, parent_ids_by_import_item, *, _create=False):
    """Resolve confirmed norm memberships before applying historical attribution."""
    from apps.license.services.norm_transaction_attribution import load_norm_attributions

    boe_rows, allotment_rows = list(boe_rows), list(allotment_rows)
    scoped = load_norm_attributions(boe_rows, allotment_rows, create=_create)
    return {
        **_load_legacy_attributions(
            [row for row in boe_rows if ("BOE", row.pk) not in scoped],
            [row for row in allotment_rows if ("ALLOTMENT", row.pk) not in scoped],
            parent_ids_by_import_item, _create=_create,
        ),
        **scoped,
    }


def _load_legacy_attributions(boe_rows, allotment_rows, parent_ids_by_import_item, *, _create=False):
    """Read transaction child identities in batches. Reports always call this read-only."""
    from apps.allotment.models import AllotmentItems
    from apps.bill_of_entry.models import RowDetails
    from apps.license.models import LicenseImportItemsModel
    from apps.reconciliation.models import BOEAllotmentAllocation

    boe_ids = [row.pk for row in boe_rows]
    allotment_ids = [row.pk for row in allotment_rows]
    if not boe_ids and not allotment_ids:
        return {}
    boes = list(RowDetails.objects.filter(
        pk__in=boe_ids, bill_of_entry__isnull=False, transaction_type=DEBIT,
    ).order_by().values_list(
        "pk", "sr_number_id", "bill_of_entry_id", "bill_of_entry__product_name",
        "bill_of_entry__planning_target_item_id", "attributed_sub_item_id", "sr_number__hs_code__hs_code",
        "sub_item_attribution_exception",
    ))
    allotments = list(_allotment_values(AllotmentItems.objects.filter(pk__in=allotment_ids)))
    links = list(BOEAllotmentAllocation.objects.filter(
        row_details_id__in=[row[0] for row in boes],
        is_current=True, status=BOEAllotmentAllocation.STATUS_ACTIVE,
        allotment_item__item_id__isnull=False,
    ).order_by().values_list("row_details_id", "allotment_item_id"))
    linked_allotments = {values[0]: values for values in _allotment_values(
        AllotmentItems.objects.filter(pk__in={pk for _, pk in links}),
    )}
    allotment_documents = _document_targets("allotment", {row[5] for row in allotments} | {
        row[5] for row in linked_allotments.values()
    })
    links_by_boe = defaultdict(list)
    for boe_id, allotment_id in links:
        if allocation := linked_allotments.get(allotment_id):
            links_by_boe[boe_id].append(allocation)

    boe_documents = _document_targets("boe", {row[2] for row in boes})
    sources_by_document = defaultdict(set)
    scoped_documents = set()
    for document_id, source_id, membership_id in RowDetails.objects.filter(
        bill_of_entry_id__in={row[2] for row in boes}, transaction_type=DEBIT,
    ).order_by().values_list("bill_of_entry_id", "sr_number_id", "sr_number__confirmed_norm_parent_id").distinct():
        sources_by_document[document_id].add(source_id)
        if membership_id:
            scoped_documents.add(document_id)
    extra_source_ids = {
        source_id for sources in sources_by_document.values() for source_id in sources
    } - parent_ids_by_import_item.keys()
    extra_parents = load_parent_ids(LicenseImportItemsModel.objects.filter(pk__in=extra_source_ids)
                                    .select_related("hs_code"))
    parents_by_document = {
        document_id: {parent_ids_by_import_item.get(source_id, extra_parents.get(source_id)) for source_id in sources}
        for document_id, sources in sources_by_document.items()
    }

    parent_ids = set(parent_ids_by_import_item.values())
    parents = ItemNameModel.objects.filter(
        pk__in=parent_ids, parent__isnull=True, is_active=True, is_tombstone=False,
    ).order_by("pk")
    if _create:
        # The caller holds the BOE write transaction. Lock parents in a fixed order
        # before checking the master so concurrent debits see the same child.
        parents = parents.select_for_update(no_key=True)
    parent_names = dict(parents.values_list("pk", "normalized_name"))
    parent_ids = parent_names.keys()
    children = list(ItemNameModel.objects.filter(parent_id__in=parent_ids)
                    .order_by().values_list("pk", "parent_id", "normalized_name", "is_active", "is_tombstone"))
    grouped_parents = {parent for _, parent, _, _, tombstone in children if not tombstone}
    child_parents = {pk: parent for pk, parent, *_ in children}
    exact_children = {
        (parent, key): (pk, active and not tombstone) for pk, parent, key, active, tombstone in children
    }

    approvals = import_item_approval.decisions_for(
        (name, norm_hsn(hsn)) for _, source_id, _, name, _, _, hsn, _ in boes
        if name and parent_ids_by_import_item.get(source_id) in grouped_parents
    )
    active_children = {pk for pk, _, _, active, tombstone in children if active and not tombstone}
    moved_targets = {}
    if approvals:
        from django.db.models import F

        from apps.license.models import ImportItemMappingApprovalVersion

        for approval_id, detail in ImportItemMappingApprovalVersion.objects.filter(
            approval_id__in={approval.pk for approval in approvals.values()},
            version=F("approval__version"), detail__child_item_id__isnull=False,
        ).values_list("approval_id", "detail"):
            if detail.get("previous_item_ids") == [detail["child_item_id"]]:
                moved_targets[approval_id] = detail["child_item_id"]
    # These selections may belong to another hierarchy. Detect conflicts rather
    # than converting them into a fallback or an automatically created product.
    target_ids = set(boe_documents.values()) | set(allotment_documents.values())
    target_ids.update(pk for approval in approvals.values() for pk in approval.approved_item_ids)
    target_ids.update(target for row in boes for target in row[4:6] if target is not None)
    for row in [*allotments, *linked_allotments.values()]:
        target_ids.update(target for target in (row[2], row[3], row[6]) if target is not None)
    child_parents.update(dict(ItemNameModel.objects.filter(
        pk__in=target_ids - child_parents.keys(), parent__isnull=False,
    ).values_list("pk", "parent_id")))
    existing_names = dict(ItemNameModel.objects.filter(
        name__in={product.strip() for _, _, _, product, *_ in boes if product},
    ).values_list("name", "parent_id"))

    result = {}
    for values in allotments:
        pk, source_id, *_ = values
        parent_id = parent_ids_by_import_item.get(source_id)
        if parent_id not in parent_ids:
            parent_id = None
        direct, document_target = _allotment_targets(values, allotment_documents)
        result["ALLOTMENT", pk] = (
            Attribution(exception="unverified_parent") if parent_id is None else
            _match_targets(direct, parent_id, child_parents)
            or _match_targets({document_target}, parent_id, child_parents)
            or Attribution(exception="unattributed_allotment" if parent_id in grouped_parents else "")
        )

    created_children = {}
    for pk, source_id, document_id, product, header_target, saved_child, hsn, saved_exception in boes:
        parent_id = parent_ids_by_import_item.get(source_id)
        if parent_id not in parent_ids:
            result["BOE", pk] = Attribution(exception="unverified_parent")
            continue

        # A ledger allocation can support attribution only for this exact source.
        linked_targets = set()
        for allocation in links_by_boe[pk]:
            if allocation[1] == source_id:
                direct, document_target = _allotment_targets(allocation, allotment_documents)
                linked_targets.update(direct if direct else {document_target})
        resolved = (
            _match_targets({saved_child}, parent_id, child_parents)
            or _match_targets(linked_targets, parent_id, child_parents)
            or _match_targets({boe_documents.get(document_id, header_target)}, parent_id, child_parents)
        )
        if resolved or parent_id not in grouped_parents:
            result["BOE", pk] = resolved or Attribution()
            continue

        product = product or ""
        approval = approvals.get((product, norm_hsn(hsn)))
        if approval and len(approval.approved_item_ids) > 1:
            result["BOE", pk] = Attribution(exception="ambiguous_boe_product_mapping")
            continue
        if approval and not approval.item_id:
            result["BOE", pk] = Attribution(exception="cleared_boe_product_mapping")
            continue
        if approval and len(approval.approved_item_ids) == 1:
            child_id = moved_targets.get(approval.pk) if approval.item_id == parent_id else None
            targets = {child_id} if child_id else set(approval.approved_item_ids)
            mapped = _match_targets(targets, parent_id, child_parents)
            if mapped and mapped.child_id and (
                not approval.item.is_active or approval.item.is_tombstone
                or (child_id is not None and child_id not in active_children)
            ):
                mapped = Attribution(exception="inactive_child_mapping")
            if mapped:
                result["BOE", pk] = mapped
                continue

        product_key = ItemNameModel.normalize_name(product)
        if product_key and product_key == parent_names[parent_id]:
            # The group head is itself a member (usually the heaviest): carried by the parent, no exception, whatever else
            # shares the document (no child is chosen).
            result["BOE", pk] = Attribution()
        elif document_id in scoped_documents or parents_by_document[document_id] != {parent_id}:
            result["BOE", pk] = Attribution(exception="ambiguous_boe_product_source")
        elif not product.strip():
            result["BOE", pk] = Attribution(exception="missing_boe_product")
        elif match := exact_children.get((parent_id, product_key)):
            child_id, active = match
            result["BOE", pk] = Attribution(child_id=child_id) if active else Attribution(exception="inactive_child_mapping")
        elif product.strip() in existing_names and existing_names[product.strip()] != parent_id:
            result["BOE", pk] = Attribution(exception="conflicting_boe_product_name")
        elif _create:
            key = parent_id, product_key
            if key not in created_children:
                created_children[key] = _create_child(parent_id, product)
            result["BOE", pk] = created_children[key]
        else:
            result["BOE", pk] = Attribution(
                exception=saved_exception or "unattributed_boe_product", pending_product=product,
            )
    return result


def _create_child(parent_id, description):
    key = ItemNameModel.normalize_name(description)
    existing = ItemNameModel.objects.filter(parent_id=parent_id, normalized_name=key).first()
    if existing:
        if existing.is_active and not existing.is_tombstone:
            return Attribution(child_id=existing.pk)
        return Attribution(exception="inactive_child_mapping")
    try:
        with transaction.atomic():
            child = ItemNameModel.objects.create(parent_id=parent_id, name=description.strip())
            register_generated_item_name(child)
    except MasterServiceUnavailable:
        return Attribution(exception="mds_child_unavailable")
    except ValidationError:
        return Attribution(exception="mds_child_rejected")
    except IntegrityError:
        # A globally registered name could already belong to another parent.
        # Reusing or moving that identity would change an existing relationship.
        return Attribution(exception="conflicting_boe_product_name")
    return Attribution(child_id=child.pk)


@transaction.atomic
def attribute_boe_documents(document_ids, *, apply=False):
    """Resolve selected visible BOEs and optionally record missing attribution."""
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails, annotate_and_exclude_hidden
    from apps.license.models import LicenseImportItemsModel

    documents = annotate_and_exclude_hidden(BillOfEntryModel.objects.filter(pk__in=document_ids))
    if apply:
        documents = list(documents.order_by("pk").select_for_update(of=("self",)).values_list("pk", flat=True))
    else:
        documents = documents.order_by().values_list("pk", flat=True)
    rows = list(RowDetails.objects.filter(
        bill_of_entry_id__in=documents, transaction_type=DEBIT,
    ).only("sr_number_id", "attributed_sub_item_id", "sub_item_attribution_exception", "child_membership_id"))
    sources = LicenseImportItemsModel.objects.filter(pk__in={row.sr_number_id for row in rows}).select_related("hs_code")
    parent_ids = load_parent_ids(sources)
    decisions = load_attributions(rows, [], parent_ids, _create=apply)
    if not apply:
        return decisions
    changed = []
    for row in rows:
        decision = decisions["BOE", row.pk]
        exception = decision.exception if decision.exception in MDS_CHILD_EXCEPTIONS else ""
        needs_update = row.sub_item_attribution_exception != exception
        row.sub_item_attribution_exception = exception
        if decision.child_id and row.attributed_sub_item_id != decision.child_id:
            row.attributed_sub_item_id = decision.child_id
            needs_update = True
        if decision.child_membership_id and row.child_membership_id != decision.child_membership_id:
            row.child_membership_id = decision.child_membership_id
            needs_update = True
        if needs_update:
            changed.append(row)
    if changed:
        RowDetails.objects.bulk_update(changed, ["attributed_sub_item", "sub_item_attribution_exception", "child_membership"])
        invalidate_item_pivot_on_commit()
    return decisions
