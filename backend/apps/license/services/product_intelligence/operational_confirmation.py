"""Product identification for operational lines linked to licence import items."""
from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q

from apps.allotment.models import AllotmentItems
from apps.bill_of_entry.models import RowDetails, annotate_and_exclude_hidden
from apps.license.models import LicenseImportItemsModel, ProductIdentificationConfirmation
from apps.license.services.product_intelligence import import_item_approval as ia
from apps.license.services.product_matching import MatchValidationError


class OperationalConfirmationConflict(Exception):
    """The source, document or approved mapping changed after review."""


C = ProductIdentificationConfirmation
RELATIONSHIPS = {
    C.BOE: (RowDetails, "bill_of_entry", "sr_number"),
    C.ALLOTMENT: (AllotmentItems, "allotment", "item"),
}


def _relationships(kind):
    try:
        return RELATIONSHIPS[kind]
    except KeyError:
        raise MatchValidationError("Choose BOE or Allotment.") from None


def _query(kind, q="", hsn=""):
    model, document, source = _relationships(kind)
    rows = model.objects.filter(**{f"{document}__isnull": False}).order_by("-pk")
    if kind == C.BOE:
        rows = annotate_and_exclude_hidden(rows, boe_field=document)
    if hsn:
        rows = rows.alias(workspace_hsn=ia._HsnTrim(f"{source}__hs_code__hs_code")).filter(workspace_hsn=hsn)
    q = q.strip()
    if q:
        matches = (
            Q(**{f"{source}__description__icontains": q})
            | Q(**{f"{source}__hs_code__hs_code__icontains": q})
            | Q(**{f"{source}__license__license_number__icontains": q})
        )
        if kind == C.BOE:
            matches |= Q(bill_of_entry__bill_of_entry_number__icontains=q)
        else:
            matches |= Q(allotment__invoice__icontains=q)
            if q.isascii() and q.isdecimal() and len(q) <= 18:
                matches |= Q(allotment_id=int(q))
        rows = rows.filter(matches)
    return rows


def _source_rows(source_ids):
    return LicenseImportItemsModel.objects.filter(pk__in=source_ids).select_related("hs_code").order_by()


def _confirmed_ids(kind, rows):
    _, document, source = _relationships(kind)
    confirmations = C.objects.filter(
        kind=kind,
        row_id=OuterRef("pk"),
        document_id=OuterRef(f"{document}_id"),
        import_item_id=OuterRef(f"{source}_id"),
        source_revision=OuterRef(f"{source}__mapping_source_revision"),
        approval__is_active=True,
        approval_version=F("approval__version"),
    )
    candidates = list(rows.filter(
        Exists(confirmations), **{f"{source}__mapping_reapproval_required": False},
    ).order_by().values_list("pk", f"{source}_id", f"{document}_id", f"{source}__mapping_source_revision"))
    if not candidates:
        return []
    covered = ia.valid_coverage(list(_source_rows({source_id for _, source_id, _, _ in candidates})))
    persisted = set(C.objects.filter(kind=kind, row_id__in=[pk for pk, *_ in candidates],
                                    approval__is_active=True, approval_version=F("approval__version")).values_list(
        "row_id", "import_item_id", "document_id", "source_revision", "approval_id", "approval_version",
    ))
    return [
        pk for pk, source_id, document_id, revision in candidates
        if (approval := covered.get(source_id))
        and (pk, source_id, document_id, revision, approval.pk, approval.version) in persisted
    ]


def _approved_names(approval):
    if not approval or not approval.item_id:
        return []
    return sorted(
        ({"id": name.pk, "name": name.name} for name in (approval.item, *approval.additional_items.all())),
        key=lambda name: name["id"],
    )


def approved_names_by_source(records):
    """Batch presentation for ordinary BOE and allotment details."""
    coverage = ia.valid_coverage(records)
    return {pk: _approved_names(approval) for pk, approval in coverage.items()}


def _serialize(kind, row, approval, *, conflict=False, confirmation=None):
    _, document_field, source_field = _relationships(kind)
    document = getattr(row, document_field)
    source = getattr(row, source_field)
    names = _approved_names(approval)
    if confirmation:
        status = "CONFIRMED"
    elif names:
        status = "PENDING"
    elif conflict:
        status = "CONFLICT"
    else:
        status = "NEEDS_MAPPING"
    is_boe = kind == C.BOE
    date = document.bill_of_entry_date if is_boe else document.created_on.date()
    return {
        "id": row.pk,
        "import_item_id": source.pk if source else None,
        "document_id": document.pk,
        "source_revision": source.mapping_source_revision if source else None,
        "number": document.bill_of_entry_number if is_boe else (document.invoice or f"Allotment #{document.pk}"),
        "date": date.isoformat() if date else None,
        "licence_number": source.license.license_number if source else "",
        "serial_number": source.serial_number if source else None,
        "hsn": source.hs_code.hs_code if source and source.hs_code_id else "",
        "description": source.description if source else "",
        "items": names,
        "status": status,
        "approval_id": approval.pk if names else None,
        "approval_version": approval.version if names else None,
        "confirmed_on": confirmation.confirmed_on.isoformat() if confirmation else None,
        "qty": row.qty,
        "cif_inr": row.cif_inr,
        "cif_fc": row.cif_fc,
    }


def _pending_queryset(kind, q="", hsn=""):
    rows = _query(kind, q, hsn)
    return rows.exclude(pk__in=_confirmed_ids(kind, rows))


def pending_count(kind):
    return _pending_queryset(kind).count()


def pending_rows(kind, *, q="", hsn="", offset=0, limit=50):
    _, document, source = _relationships(kind)
    offset, limit = max(offset, 0), max(1, min(limit, 200))
    pending = _pending_queryset(kind, q, hsn)
    selected = pending.select_related(document, f"{source}__hs_code", f"{source}__license")
    rows = list(selected[offset:offset + limit])
    sources = {item.pk: item for row in rows if (item := getattr(row, source)) is not None}
    covered = ia.valid_coverage(list(sources.values()))
    unresolved = ia.coverage([item for pk, item in sources.items()
                              if pk not in covered and not item.mapping_reapproval_required])
    return {
        "rows": [
            _serialize(kind, row, covered.get(getattr(row, f"{source}_id")),
                       conflict=bool(
                           (decision := unresolved.get(getattr(row, f"{source}_id"))) and decision.item_id,
                       ))
            for row in rows
        ],
        "total": pending.count(),
        "offset": offset,
        "limit": limit,
    }


@transaction.atomic
def confirm(kind, *, row_id, approval_id, approval_version, user, source_revision=None, import_item_id=None, document_id=None):
    _, document, source = _relationships(kind)
    link_fields = (f"{document}_id", f"{source}_id")
    links = _query(kind).filter(pk=row_id).values_list(*link_fields).first()
    if links is None or links[1] is None:
        raise OperationalConfirmationConflict("This record needs a linked Licence Import Item before it can be confirmed.")
    if ((document_id is not None and document_id != links[0])
            or (import_item_id is not None and import_item_id != links[1])):
        raise OperationalConfirmationConflict("This record's source changed. Refresh the queue and review it again.")

    # Mapping writes acquire the decision before the source. A no-key lock
    # lets unrelated operational writes keep taking FK key-share locks.
    approval = ia.A.objects.select_for_update(no_key=True).filter(pk=approval_id, is_active=True, version=approval_version).first()
    current_source = _source_rows([links[1]]).select_for_update(no_key=True, of=("self",)).first()
    if (not approval or current_source is None
            or (source_revision is not None and source_revision != current_source.mapping_source_revision)):
        raise OperationalConfirmationConflict("The product approval changed. Refresh the queue and review it again.")
    row = (_query(kind).select_related(document, f"{source}__hs_code", f"{source}__license")
           .select_for_update(no_key=True, of=("self",)).filter(pk=row_id).first())
    if row is None or (getattr(row, link_fields[0]), getattr(row, link_fields[1])) != links:
        raise OperationalConfirmationConflict("This record's source changed. Refresh the queue and review it again.")
    # Validate the same source that was locked.
    current_source.license = getattr(row, source).license
    setattr(row, source, current_source)
    covered = ia.valid_coverage([current_source]).get(current_source.pk)
    if not covered or covered.pk != approval.pk or not covered.approved_item_ids:
        raise OperationalConfirmationConflict("Approve the Item Name in Licence Import Item before confirming this record.")

    confirmation, created = C.objects.get_or_create(
        kind=kind, row_id=row.pk, document_id=links[0], import_item_id=links[1],
        source_revision=current_source.mapping_source_revision, approval=approval, approval_version=approval.version,
        defaults={"confirmed_by": user},
    )
    return {
        "row": _serialize(kind, row, covered, confirmation=confirmation),
        "action": "CONFIRMED" if created else "UNCHANGED",
    }
