"""Exact product groups and document-level planning selections for the workspace."""
from collections import Counter

from django.db import transaction
from django.db.models import BigIntegerField, Exists, F, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce

from apps.bill_of_entry.models import annotate_and_exclude_hidden
from apps.core.cache_utils import invalidate_cache
from apps.core.models import ItemNameModel
from apps.license.models import LicenseImportItemsModel
from apps.license.services.product_intelligence import import_item_approval as ia
from apps.license.services.product_intelligence import operational_confirmation as operational
from apps.license.services.product_intelligence.source_name_mapping import Spec
from apps.license.services.product_matching import MatchValidationError

C = operational.C
KINDS = tuple(operational.RELATIONSHIPS)
FIELDS = ("kind", "id", "number", "native_name", "planning_id", "planning_name", "confirmation_id")
# Positive line IDs belong to the previous line-level workspace.
DOCUMENT_DECISION = 0


def _history(kind):
    return C.objects.filter(
        kind=kind, row_id=DOCUMENT_DECISION, document_id=OuterRef("pk"), planning_item__isnull=False,
    )


def _documents(kind):
    documents = Spec(kind).Header.objects.all()
    return annotate_and_exclude_hidden(documents) if kind == C.BOE else documents


def _reference(kind):
    return "bill_of_entry_number" if kind == C.BOE else "invoice"


def _records(kind):
    history = _history(kind).order_by("-pk")
    return _documents(kind).annotate(
        kind=Value(kind),
        number=F(_reference(kind)),
        native_name=F(Spec(kind).name_field),
        planning_id=Coalesce(
            Subquery(history.values("planning_item_id")[:1]), "planning_target_item_id", output_field=BigIntegerField(),
        ),
        planning_name=Coalesce(Subquery(history.values("planning_item__name")[:1]), "planning_target_item__name"),
        confirmation_id=Subquery(history.values("pk")[:1]),
    )


def _identity(row):
    name = row["native_name"]
    if not (name or "").strip():
        return None
    # Keep the existing API identity shape. Its description is the native document name.
    return {"item_id": None, "description": name, "hsn": ""}


def _selection(row):
    return {"id": row["planning_id"], "name": row["planning_name"]} if row["planning_id"] else None


def _serialize(row):
    identity = _identity(row)
    label = "BOE" if row["kind"] == C.BOE else "Allotment"
    return {
        "kind": row["kind"], "id": row["id"], "document_id": row["id"],
        "number": row["number"] or f"{label} #{row['id']}",
        "product_name": row["native_name"] or "", "planning_item": _selection(row), "identity": identity,
        "status": "CONFIRMED" if row["confirmation_id"] else "PENDING" if identity else "NEEDS_MAPPING",
    }


def _queue(kind, q="", *, pending=True):
    confirmed = Exists(_history(kind))
    documents = _documents(kind).filter(~confirmed if pending else confirmed)
    if q:
        matches = Q(**{f"{Spec(kind).name_field}__icontains": q}) | Q(**{f"{_reference(kind)}__icontains": q})
        if kind == C.ALLOTMENT and q.isascii() and q.isdecimal() and len(q) <= 18:
            matches |= Q(pk=int(q))
        documents = documents.filter(matches)
    return documents


def pending_counts():
    return {kind: _queue(kind).count() for kind in KINDS}


def select_matching(*, q, limit):
    candidates = [
        _queue(kind, q).annotate(kind=Value(kind), native_name=F(Spec(kind).name_field))
        .filter(native_name__regex=r"[^[:space:]]").order_by("-id").values_list("id", "kind", "native_name")[:limit]
        for kind in KINDS
    ]
    ids = candidates[0].union(*candidates[1:], all=True).order_by("-id", "kind")[:limit]
    return [{"kind": kind, "document_id": pk, "product_name": name} for pk, kind, name in ids]


def workspace_rows(*, q="", offset=0, limit=50, state="pending"):
    pending = state == "pending"
    selected = {kind: _queue(kind, q, pending=pending) for kind in KINDS}
    totals = {kind: query.count() for kind, query in selected.items()}
    counts = totals if pending and not q else pending_counts()

    # Merge IDs before loading related fields. Offset pagination stays stable
    # when row IDs overlap between the two source tables.
    end = offset + limit
    boe, allotment = (
        query.annotate(kind=Value(kind)).order_by("-id").values_list("id", "kind")[:end]
        for kind, query in selected.items()
    )
    page = list(boe.union(allotment, all=True).order_by("-id", "kind")[offset:end])
    records = {}
    for kind in KINDS:
        ids = [row_id for row_id, source_kind in page if source_kind == kind]
        records.update({
            (row["id"], kind): _serialize(row)
            for row in _records(kind).filter(pk__in=ids).order_by().values(*FIELDS)
        })
    return {
        "rows": [records[key] for key in page if key in records],
        "total": sum(totals.values()), "offset": offset, "limit": limit, "counts": counts,
    }


def _anchor(kind, row_id):
    row = _records(kind).filter(pk=row_id).values(*FIELDS).first()
    if row is None or _identity(row) is None:
        raise operational.OperationalConfirmationConflict("This record needs a Product Name or Item Name on its source document.")
    return row


def _target(item_id, *, lock=False, any_state=False):
    targets = ItemNameModel.objects.filter(pk=item_id)
    if not any_state:
        targets = targets.filter(is_active=True)
    if lock:
        targets = targets.select_for_update(no_key=True)
    if not targets.exists():
        raise MatchValidationError("Choose an active Planning Item Name.")


def _document_norm_ids(rows):
    norm_ids = set()
    for kind in KINDS:
        spec = Spec(kind)
        ids = [row["id"] for row in rows if row["kind"] == kind]
        norm_ids |= set(spec.Child.objects.filter(**{f"{spec.fk}__in": ids}).values_list(
            f"{spec.item_field}__license__export_license__norm_class", flat=True))
    norm_ids.discard(None)
    return norm_ids


def _prepare_target(item_id, rows):
    """Mapping to a Planning Item Name makes it usable: activate it and add the norms of the documents' licences."""
    item = ItemNameModel.objects.select_for_update().get(pk=item_id)
    if not item.is_active:
        item.is_active = True
        item.save(update_fields=["is_active"])
    norm_ids = _document_norm_ids(rows)
    if norm_ids:
        item.norms.add(*norm_ids)


def _save_group_links(item_id, extra_ids, conditions, rows, user):
    """Add the extra names to the main item's planning group on each norm that already has one, with their Link rules.

    A norm without an active group for the item is skipped, and so is a name already in another group on that norm.
    Returns the norm ids that were updated.
    """
    from apps.core.models import ItemNameChildMembership, ItemNameNormMembership, SionNormClassModel
    from apps.license.services.group_membership_sync import members_for, sync_group_members

    updated = []
    for norm in SionNormClassModel.objects.filter(pk__in=_document_norm_ids(rows)):
        group = ItemNameNormMembership.objects.filter(norm=norm, parent_id=item_id, is_active=True).first()
        if group is None:
            continue
        taken = set(ItemNameChildMembership.objects.filter(is_active=True, norm_parent__is_active=True, norm_parent__norm=norm)
                    .exclude(norm_parent=group).values_list("product_id", flat=True))
        add = [pk for pk in extra_ids if pk not in taken and pk != item_id]
        if not add:
            continue
        members = [m.product for m in members_for(norm.pk, item_id)] + list(ItemNameModel.objects.filter(pk__in=add))
        sync_group_members(norm, ItemNameModel.objects.get(pk=item_id), list({m.pk: m for m in members}.values()), user,
                           {pk: conditions.get(str(pk)) for pk in add})
        updated.append(norm.pk)
    return updated


def _queue_sion_replans(norm_ids):
    """Same as saving a planning rule: queue a SION replan (only when PLANNING_RULE_SAVE_APPLIES is on)."""
    from django.conf import settings

    if not norm_ids or not getattr(settings, "PLANNING_RULE_SAVE_APPLIES", False):
        return
    from apps.license.models import LicenseDetailsModel, LicenseReplanRequest
    from apps.license.services.replan_requests import request_license_replan
    from apps.license.tasks import replan_sion_batch

    for sion_id in norm_ids:
        ids = list(LicenseDetailsModel.objects.filter(export_license__norm_class_id=sion_id).values_list("pk", flat=True).distinct())
        reqs = [request_license_replan(license_id=i, reason="rule_saved", scope=LicenseReplanRequest.SCOPE_SION, sion_id=sion_id,
                                       source_model="group_member_link_rule", source_pk=sion_id, dispatch=False) for i in ids]
        transaction.on_commit(lambda r=[x.pk for x in reqs]: replan_sion_batch.delay(r))


def _selected_documents(kind, condition, *, lock):
    if lock:
        # Read history after the document locks are held, so a concurrent
        # confirmation that just added an audit entry is visible.
        ids = list(_documents(kind).filter(condition).order_by("pk")
                   .select_for_update(no_key=True, of=("self",)).values_list("pk", flat=True))
        condition = Q(pk__in=ids)
    return list(_records(kind).filter(condition).order_by("pk").values(*FIELDS))


def _linked_allotment_ids(boe_ids):
    if not boe_ids:
        return set()
    from apps.reconciliation.models import BOEAllotmentAllocation

    direct = Spec(C.BOE).Header.objects.filter(pk__in=boe_ids, allotment__isnull=False)
    allocations = BOEAllotmentAllocation.objects.filter(
        row_details__bill_of_entry_id__in=boe_ids, allotment_item__allotment__isnull=False,
        is_current=True, status=BOEAllotmentAllocation.STATUS_ACTIVE,
    )
    return (
        set(direct.order_by().values_list("allotment__pk", flat=True))
        | set(allocations.order_by().values_list("allotment_item__allotment_id", flat=True))
    )


_ALL = object()  # correction_key meaning "replace every selected document's earlier decision"


def _is_correction(correction_key, key):
    return correction_key is _ALL or correction_key == key


def _collect(boe_filter, allotment_filter, item_id, *, lock, correction_key=None):
    boes = _selected_documents(C.BOE, boe_filter, lock=lock)
    linked = _linked_allotment_ids([
        boe["id"] for boe in boes
        if boe["planning_id"] in (None, item_id) or _is_correction(correction_key, (C.BOE, boe["id"]))
    ])
    allotments = _selected_documents(C.ALLOTMENT, allotment_filter | Q(pk__in=linked), lock=lock)
    return boes + allotments


def _group(anchor, item_id, *, lock=False, correction=False):
    name = _identity(anchor)["description"]
    if lock:
        ia.lock_identities([(f"operational-product:{name}", "")])
    if correction:
        correction_key = (anchor["kind"], anchor["id"])
        conditions = [Q(pk=anchor["id"]) if kind == anchor["kind"] else Q(pk__in=[]) for kind in KINDS]
    else:
        correction_key = None
        conditions = [Q(**{Spec(kind).name_field: name}) for kind in KINDS]
    return _collect(*conditions, item_id, lock=lock, correction_key=correction_key)


def _counts(rows):
    counts = Counter(row["kind"] for row in rows)
    return {kind: counts[kind] for kind in KINDS}


def _classify(rows, item_id, correction_key=None):
    eligible, conflicts, confirmed = [], [], []
    for row in rows:
        if row["planning_id"] == item_id and row["confirmation_id"]:
            confirmed.append(row)
        elif row["planning_id"] not in (None, item_id) and not _is_correction(correction_key, (row["kind"], row["id"])):
            conflicts.append({
                "kind": row["kind"], "id": row["id"], "number": _serialize(row)["number"],
                "planning_item": _selection(row),
            })
        else:
            eligible.append(row)
    return eligible, conflicts, confirmed


def _summary(eligible, conflicts, confirmed, excluded):
    return {
        "eligible": _counts(eligible), "conflicts": conflicts, "already_confirmed": _counts(confirmed),
        "excluded": {kind: len(ids) for kind, ids in excluded.items()}, "excluded_ids": excluded,
    }


def _review_result(rows, item_id):
    eligible, conflicts, confirmed = _classify(rows, item_id)
    matches = {kind: [] for kind in KINDS}
    for row in eligible:
        sample = matches[row["kind"]]
        if len(sample) < 5:
            serialized = _serialize(row)
            sample.append({key: serialized[key] for key in ("id", "number")})
    return {**_summary(eligible, conflicts, confirmed, {kind: [] for kind in KINDS}), "matches": matches}


def review(kind, row_id, planning_item_id):
    _target(planning_item_id)
    return _review_result(_group(_anchor(kind, row_id), planning_item_id), planning_item_id)


def _save(rows, planning_item_id, user, correction_key=None):
    eligible, conflicts, confirmed = _classify(rows, planning_item_id, correction_key)
    # Document planning approvals are recorded independently of allocation targets.
    C.objects.bulk_create([
        C(kind=row["kind"], row_id=DOCUMENT_DECISION, document_id=row["id"], import_item_id=0,
          source_revision=0, planning_item_id=planning_item_id, approval_version=0, confirmed_by=user)
        for row in eligible
    ], batch_size=1000)
    # The Item Pivot attributes a document by its header's planning target: record the decision there too (also for
    # documents confirmed earlier whose header was never set).
    targets_set = 0
    for kind in KINDS:
        header_ids = [row["id"] for row in (*eligible, *confirmed) if row["kind"] == kind]
        if header_ids:
            # A header target is only overwritten for a bulk "replace existing" (an explicit retarget); otherwise never.
            headers = Spec(kind).Header.objects.filter(pk__in=header_ids) if correction_key is _ALL \
                else Spec(kind).Header.objects.filter(pk__in=header_ids, planning_target_item__isnull=True)
            targets_set += headers.update(
                planning_target_item_id=planning_item_id, planning_mapping_status="MAPPED_EXPLICIT", planning_mapping_source="USER_SELECTED")
    if eligible or targets_set:
        transaction.on_commit(lambda: invalidate_cache("view:item_pivot*"), robust=True)
    affected = {kind: [row["id"] for row in eligible if row["kind"] == kind] for kind in KINDS}
    return {
        **_summary(eligible, conflicts, confirmed, {kind: [] for kind in KINDS}),
        "affected_ids": affected, "updated": _counts(eligible), "targets_set": targets_set,
        "removed_pending": _counts(row for row in eligible if not row["confirmation_id"]),
    }


@transaction.atomic
def confirm_selection(*, documents, planning_item_id, preview, user, also_item_ids=(), member_conditions=None, replace_existing=False):
    names = {(row["kind"], row["document_id"]): row["product_name"] for row in documents}
    if len(names) != len(documents):
        raise MatchValidationError("Select each document once.")
    conditions = [Q(pk__in=[pk for kind, pk in names if kind == source]) for source in KINDS]
    _target(planning_item_id, any_state=not preview)
    correction = _ALL if replace_existing else None
    rows = _collect(*conditions, planning_item_id, lock=not preview, correction_key=correction)
    actual = {(row["kind"], row["id"]): row["native_name"] for row in rows}
    if any(not name.strip() or actual.get(key) != name for key, name in names.items()):
        raise operational.OperationalConfirmationConflict("A selected document changed. Review the selection again.")
    if preview:
        return _review_result(rows, planning_item_id)
    _target(planning_item_id, lock=True, any_state=True)
    result = _save(rows, planning_item_id, user, correction)
    _prepare_target(planning_item_id, rows)
    for extra in dict.fromkeys(also_item_ids):
        if extra != planning_item_id:
            _target(extra, lock=True, any_state=True)
            _prepare_target(extra, rows)
            for kind in KINDS:
                spec = Spec(kind)
                lines = LicenseImportItemsModel.objects.filter(pk__in=spec.Child.objects.filter(
                    **{f"{spec.fk}__in": [row["id"] for row in rows if row["kind"] == kind]}).values(spec.item_field))
                for line in lines:
                    line.items.add(extra)
    extras = [pk for pk in dict.fromkeys(also_item_ids) if pk != planning_item_id]
    if extras:
        result["group_norms_updated"] = _save_group_links(planning_item_id, extras, member_conditions or {}, rows, user)
        _queue_sion_replans(result["group_norms_updated"])
    return result


@transaction.atomic
def confirm(kind, *, row_id, document_id, identity, planning_item_id, expected_planning_item_id, correction, user,
            import_item_id=None, source_revision=None):
    anchor = _anchor(kind, row_id)
    if _identity(anchor) != identity:
        raise operational.OperationalConfirmationConflict("The selected product changed. Review the record again.")
    rows = _group(anchor, planning_item_id, lock=True, correction=correction)
    _target(planning_item_id, lock=True)
    anchor_key = (kind, row_id)
    current = next((row for row in rows if (row["kind"], row["id"]) == anchor_key), None)
    if current is None or _identity(current) != identity or current["id"] != document_id:
        raise operational.OperationalConfirmationConflict("The source document changed. Review the record again.")
    if current["planning_id"] not in (expected_planning_item_id, planning_item_id):
        raise operational.OperationalConfirmationConflict("The Planning Item Name changed. Review the record again.")

    return _save(rows, planning_item_id, user, anchor_key if correction else None)
