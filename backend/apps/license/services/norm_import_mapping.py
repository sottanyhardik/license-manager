"""Review and apply exact, norm-scoped Licence Import Item decisions."""
from collections import defaultdict

from django.db import transaction
from django.db.models import F

from apps.core.cache_utils import invalidate_cache, invalidate_item_pivot_on_commit
from apps.core.models import ItemNameChildMembership, ItemNameModel, ItemNameNormMembership, SionNormClassModel
from apps.license.models import (
    ImportItemNameOverride, LicenseExportItemModel, LicenseImportItemsModel,
    LicenseItemPlan, NormImportApproval, ProductIntelAuditEvent,
)
from apps.license.services.product_intelligence import import_item_approval as legacy
from apps.license.services.product_intelligence.description_mapping import norm_hsn
from apps.license.services.product_matching import MatchValidationError


def _eligible_parents():
    return ItemNameNormMembership.objects.filter(
        is_active=True, norm__is_active=True, parent__is_active=True, parent__is_tombstone=False,
    ).select_related("parent", "norm")



def configured_source_ids(records, confirmed_only=False):
    """Sources governed by the norm workflow, including ambiguous recorded norms.

    ``confirmed_only``: just the rows with a saved norm decision (planning rules may write the other norm-governed rows).
    """
    if not records:
        return set()
    if confirmed_only:
        return {row.pk for row in records if row.confirmed_norm_parent_id}
    licence_ids = set(LicenseExportItemModel.objects.filter(
        license_id__in={row.license_id for row in records},
        norm_class_id__in=_eligible_parents().values("norm_id"),
    ).values_list("license_id", flat=True))
    return {row.pk for row in records if row.confirmed_norm_parent_id or row.license_id in licence_ids}


def _norms(licence_id):
    return set(LicenseExportItemModel.objects.filter(
        license_id=licence_id, norm_class_id__isnull=False,
    ).values_list("norm_class_id", flat=True))


def _key(source):
    return legacy.exact_hash(source.description), norm_hsn(source.hs_code.hs_code if source.hs_code_id else "")


def _registered(norm_id, records):
    exact = {_key(source): source.description for source in records if source.description}
    return {
        (entry.description_hash, entry.hsn): entry
        for entry in NormImportApproval.objects.filter(
            norm_id=norm_id, description_hash__in={key[0] for key in exact},
        ).select_related("norm_parent")
        if entry.description == exact.get((entry.description_hash, entry.hsn))
    }


def workspace(licence_id, norm_id=None):
    recorded = _norms(licence_id)
    norms = SionNormClassModel.objects.filter(is_active=True)
    if recorded:
        norms = norms.filter(pk__in=recorded)
    options = list(norms.order_by("norm_class").values("id", "norm_class", "description"))
    if norm_id is None and len(recorded) == 1 and options:
        norm_id = options[0]["id"]
    if norm_id is not None and norm_id not in {option["id"] for option in options}:
        raise MatchValidationError("Choose an applicable active SION.")
    parents = list(_eligible_parents().filter(norm_id=norm_id).prefetch_related("child_memberships__product").order_by("parent__name"))
    sources = list(LicenseImportItemsModel.objects.filter(license_id=licence_id).select_related("hs_code").order_by("serial_number", "pk"))
    stored = legacy._current_links(row.pk for row in sources)
    names = dict(ItemNameModel.objects.filter(pk__in={pk for links in stored.values() for pk in links}).values_list("pk", "name"))
    registered = _registered(norm_id, sources)
    prior = legacy.coverage(sources)
    rows = []
    for row in sources:
        links = stored.get(row.pk, [])
        decision = registered.get(_key(row)) if row.description else None
        old = prior.get(row.pk)
        candidates = [parent for parent in parents if (
            (decision and decision.norm_parent_id == parent.pk)
            or (old and old.approved_item_ids == [parent.parent_id])
            or links == [parent.parent_id]
        )]
        suggestion = candidates[0] if len(candidates) == 1 else None
        rows.append({
            "id": row.pk, "description": row.description or "", "serial_number": row.serial_number,
            "hsn": norm_hsn(row.hs_code.hs_code if row.hs_code_id else ""),
            "existing_item_names": [names[pk] for pk in links if pk in names],
            "existing_item_ids": links, "confirmed_norm_parent_id": row.confirmed_norm_parent_id,
            "revision": row.mapping_source_revision,
            "suggested_parent_id": suggestion.pk if suggestion else None,
            "reason": "Exact approved description and HSN" if suggestion and decision else
            "Existing licence mapping" if suggestion else "Choose a parent after reviewing the licence source",
            "status": "review" if row.mapping_reapproval_required else "confirmed" if row.confirmed_norm_parent_id else
            "conflict" if len(links) > 1 or len(candidates) > 1 else "pending",
        })
    return {
        "norms": options, "norm_id": norm_id,
        "parents": [{
            "id": parent.pk, "item_name_id": parent.parent_id, "name": parent.parent.name,
            "children": [{"id": child.pk, "name": child.product.name}
                         for child in parent.child_memberships.all()
                         if child.is_active and child.product.is_active and not child.product.is_tombstone],
        } for parent in parents],
        "rows": rows,
    }


def _apply(source, parent, *, user, action):
    previous = legacy._current_links([source.pk]).get(source.pk, [])
    old_parent = source.confirmed_norm_parent_id
    wanted = [parent.parent_id] if parent else []
    through = LicenseImportItemsModel.items.through
    if previous != wanted:
        through.objects.filter(licenseimportitemsmodel_id=source.pk).delete()
        if parent:
            through.objects.create(licenseimportitemsmodel_id=source.pk, itemnamemodel_id=parent.parent_id)
    LicenseImportItemsModel.objects.filter(pk=source.pk).update(
        confirmed_norm_parent=parent, mapping_reapproval_required=parent is None,
        mapping_source_revision=F("mapping_source_revision") + 1,
    )
    source.confirmed_norm_parent = parent
    source.mapping_reapproval_required = parent is None
    source.mapping_source_revision += 1
    if getattr(source, "_prefetched_objects_cache", None):
        source._prefetched_objects_cache.pop("items", None)
    if parent is None or old_parent != getattr(parent, "pk", None):
        products = set(parent.child_memberships.filter(
            is_active=True, product__is_active=True, product__is_tombstone=False,
        ).values_list("product_id", flat=True)) if parent else set()
        for plan in LicenseItemPlan.objects.select_for_update(of=("self",)).filter(
            import_item=source, is_active=True, is_cancelled=False, is_deleted=False,
        ).select_related("planning_rule").order_by("pk"):
            if old_parent is None and parent and plan.item_name_id in products and (
                not plan.planning_rule_id or plan.planning_rule.sion_id in (None, parent.norm_id)
            ):
                continue
            plan.allocation_provenance = {
                **(plan.allocation_provenance or {}),
                "item_name_review": {"previous_norm_parent_id": old_parent, "norm_parent_id": parent.pk if parent else None},
            }
            plan.save(update_fields=["allocation_provenance", "modified_on"])
    ProductIntelAuditEvent.objects.create(
        action=action, user=user,
        detail={"import_item_id": source.pk, "previous_item_ids": previous, "item_ids": wanted,
                "previous_norm_parent_id": old_parent, "norm_parent_id": parent.pk if parent else None},
    )
    from apps.license.services.product_intelligence.item_name_mapping import drop_counts_cache

    invalidate_item_pivot_on_commit()
    transaction.on_commit(drop_counts_cache, robust=True)
    transaction.on_commit(lambda: invalidate_cache("view:item_report*"), robust=True)


def _selected_norm_parent(source, item_ids):
    """(existing eligible parent, norm where the Item Name can be added as a new parent) for a Confirm on this line."""
    if len(item_ids) != 1 or source.confirmed_norm_parent_id or source.pk not in configured_source_ids([source]):
        return None, None
    recorded = _norms(source.license_id)
    parents = _eligible_parents().filter(parent_id=item_ids[0])
    if recorded:
        parents = parents.filter(norm_id__in=recorded)
    if parents.count() == 1:
        return parents.first(), None
    # Not a parent of this licence's SION yet: Confirm adds it (one recorded SION, active Item Name only).
    if parents.count() == 0 and len(recorded) == 1 and ItemNameModel.objects.filter(pk=item_ids[0], is_active=True, is_tombstone=False).exists():
        return None, next(iter(recorded))
    return None, None


def can_confirm_selected(source, item_ids):
    return any(_selected_norm_parent(source, item_ids))


def confirm_selected_parent(source_id, revision, item_ids, user):
    """Workspace Confirm on a norm-governed, unconfirmed line: the chosen Item Name becomes the line's norm parent
    (same path as the norm workflow), added to the SION's planning group first when it is not a parent there yet.
    None when it does not apply, so the caller falls back to a description approval."""
    source = LicenseImportItemsModel.objects.filter(pk=source_id).first()
    if source is None:
        return None
    parent, add_to = _selected_norm_parent(source, item_ids)
    if parent is None and add_to is not None:
        parent, created = ItemNameNormMembership.objects.get_or_create(
            norm_id=add_to, parent_id=item_ids[0], defaults={"is_active": True, "created_by": user, "modified_by": user})
        if not created and not parent.is_active:
            parent.is_active, parent.modified_by = True, user
            parent.save(update_fields=["is_active", "modified_by", "modified_on"])
    if parent is None:
        return None
    confirm(source.license_id, parent.norm_id, [{"id": source_id, "parent_id": parent.pk, "revision": revision}], user)
    return {"approval": None, "action": "NORM_PARENT_CONFIRMED", "records": 1, "licences": 1, "applied": 1, "unchanged": 0,
            "overridden": 0, "conflicts": 0, "conflict_details": [], "conflict_licences": [], "mapping_change": None,
            "applied_ids": [source_id], "added_sions": [], "affected_record_ids": [source_id], "reapproved_ids": []}


@transaction.atomic
def confirm(licence_id, norm_id, changes, user):
    if type(norm_id) is not int or not isinstance(changes, list) or not changes or len(changes) > 250:
        raise MatchValidationError("Choose an applicable SION and up to 250 import items.")
    ids = [change.get("id") for change in changes if isinstance(change, dict)]
    if len(ids) != len(changes) or any(type(pk) is not int for pk in ids) or len(set(ids)) != len(ids):
        raise MatchValidationError("Choose each import item once.")
    descriptions = LicenseImportItemsModel.objects.filter(
        license_id=licence_id, pk__in=ids,
    ).values_list("description", flat=True)
    legacy.lock_approvals({key for description in descriptions for key in legacy.identity_hashes(description)})
    legacy.lock_licences([licence_id])
    applicable = _norms(licence_id)
    if (applicable and norm_id not in applicable) or not SionNormClassModel.objects.filter(pk=norm_id, is_active=True).exists():
        raise MatchValidationError("Choose an applicable active SION.")
    sources = {row.pk: row for row in LicenseImportItemsModel.objects.select_for_update(of=("self",)).filter(
        license_id=licence_id, pk__in=ids,
    ).select_related("hs_code").order_by("pk")}
    if sources.keys() != set(ids):
        raise MatchValidationError("An import item does not belong to this licence.")
    parents = _eligible_parents().filter(norm_id=norm_id).in_bulk()
    previous = legacy.coverage(sources.values())
    stored = legacy._current_links(ids)
    registered = _registered(norm_id, sources.values())
    overrides = set(ImportItemNameOverride.objects.filter(import_item_id__in=ids).values_list("import_item_id", flat=True))
    edited = {}  # exact identity -> (shared approval, old parent id, new parent): a confirmed mapping edited for all matching records
    for change in changes:
        row = sources[change["id"]]
        parent_id = change.get("parent_id")
        if type(change.get("revision")) is not int or change["revision"] != row.mapping_source_revision:
            raise MatchValidationError("An import item changed. Refresh the mapping review.")
        if type(parent_id) not in (int, type(None)) or (parent_id is not None and parent_id not in parents):
            raise MatchValidationError("The selected parent does not belong to this SION.")
        parent = parents.get(parent_id)
        approved = previous.get(row.pk)
        # Editing a confirmed mapping (owner 2026-12-23): without "licence only" the new parent replaces the shared approval.
        shared = registered.get(_key(row)) if parent and row.description and change.get("licence_only") is not True else None
        editing = bool(shared and shared.norm_parent_id != parent.pk and row.confirmed_norm_parent_id == shared.norm_parent_id)
        if parent and (
            (approved and approved.approved_item_ids != [parent.parent_id] and not editing)
            or (row.pk in overrides and stored.get(row.pk, []) != [parent.parent_id])
        ):
            raise MatchValidationError("Resolve the conflicting existing approval or override before confirming this parent.")
        if parent is None and (row.confirmed_norm_parent_id is None or row.pk in overrides):
            raise MatchValidationError("Clear an existing norm decision without a separate row override.")
        if parent and row.description and change.get("licence_only") is not True:
            key = _key(row)
            current = registered.get(key)
            if editing:
                edited[key] = (current, current.norm_parent_id, parent)
            elif current and current.norm_parent_id != parent.pk:
                raise MatchValidationError("A different exact approval already exists for this SION. Use a licence-only decision to keep that approval.")
            if all(key) and not current:
                entry, _ = NormImportApproval.objects.get_or_create(
                    norm_id=norm_id, description_hash=key[0], hsn=key[1],
                    defaults={"description": row.description, "norm_parent": parent, "approved_by": user},
                )
                if entry.description != row.description or entry.norm_parent_id != parent.pk:
                    raise MatchValidationError("A different exact approval already exists for this SION. Use a licence-only decision to keep that approval.")
                registered[key] = entry
        if parent_id == row.confirmed_norm_parent_id and not row.mapping_reapproval_required:
            continue
        action = "norm_import_mapping_cleared"
        if parent:
            action = "norm_import_mapping_local" if change.get("licence_only") is True else "norm_import_mapping_confirmed"
        _apply(row, parent, user=user, action=action)
    result = workspace(licence_id, norm_id)
    if edited:
        result["edited"] = _propagate_edit(edited, ids, user)
    return result


def _propagate_edit(edited, done_ids, user):
    """Revise each shared approval and move every other confirmed record with the same exact identity to the new parent.

    Records with their own Item Name override that disagrees stay where they are (counted as ``skipped``).
    """
    moved, skipped, licences = 0, 0, set()
    for key, (entry, old_parent_id, parent) in edited.items():
        entry.norm_parent, entry.approved_by = parent, user
        entry.save(update_fields=["norm_parent", "approved_by"])
        peers = [row for row in LicenseImportItemsModel.objects.filter(
            confirmed_norm_parent_id=old_parent_id, description=entry.description,
        ).exclude(pk__in=done_ids).select_related("hs_code").order_by("pk") if _key(row) == key]
        if not peers:
            continue
        legacy.lock_licences(sorted({row.license_id for row in peers}))
        locked = {row.pk: row for row in LicenseImportItemsModel.objects.select_for_update(of=("self",)).filter(
            pk__in=[row.pk for row in peers]).select_related("hs_code").order_by("pk")}
        overrides = set(ImportItemNameOverride.objects.filter(import_item_id__in=locked).values_list("import_item_id", flat=True))
        links = legacy._current_links(locked)
        for pk, row in locked.items():
            if row.confirmed_norm_parent_id != old_parent_id or (pk in overrides and links.get(pk, []) != [parent.parent_id]):
                skipped += 1
                continue
            _apply(row, parent, user=user, action="norm_import_mapping_edited")
            moved += 1
            licences.add(row.license_id)
    return {"records": moved, "licences": len(licences), "skipped": skipped}


def apply_inherited(records):
    """Run under existing source and licence locks. Return handled source IDs."""
    handled = set()
    if not records or not ItemNameNormMembership.objects.filter(is_active=True).exists():
        return handled
    recorded = defaultdict(set)
    for licence_id, norm_id in LicenseExportItemModel.objects.filter(
        license_id__in={row.license_id for row in records}, norm_class_id__isnull=False,
    ).values_list("license_id", "norm_class_id"):
        recorded[licence_id].add(norm_id)
    parents = _eligible_parents().in_bulk()
    configured = {parent.norm_id for parent in parents.values()}
    grouped = defaultdict(list)
    for row in records:
        norms = recorded[row.license_id]
        if row.confirmed_norm_parent_id or norms & configured:
            handled.add(row.pk)
        if len(norms) == 1 and norms & configured:
            grouped[next(iter(norms))].append(row)
    for norm_id, rows in grouped.items():
        registry = _registered(norm_id, rows)
        previous = legacy.coverage(rows)
        override_ids = set(ImportItemNameOverride.objects.filter(
            import_item_id__in=[row.pk for row in rows],
        ).values_list("import_item_id", flat=True))
        links = legacy._current_links(row.pk for row in rows)
        # A norm parent plus its own planning-group members is one decision (a rule links the whole group to a line).
        allowed = defaultdict(set)
        for membership_id, product_id in ItemNameChildMembership.objects.filter(
            is_active=True, norm_parent_id__in=list(parents),
        ).values_list("norm_parent_id", "product_id"):
            allowed[membership_id].add(product_id)
        fits = lambda ids, p: p.parent_id in ids and set(ids) <= {p.parent_id} | allowed[p.pk]
        for row in rows:
            if row.mapping_reapproval_required or row.confirmed_norm_parent_id or row.pk in override_ids or not row.description:
                continue
            entry = registry.get(_key(row))
            older = previous.get(row.pk)
            if entry:
                parent = parents.get(entry.norm_parent_id)
            else:
                candidates = [p for p in parents.values()
                              if p.norm_id == norm_id and older and fits(older.approved_item_ids, p)]
                parent = candidates[0] if len(candidates) == 1 and all(_key(row)) else None
            conflict = bool(entry and parent is None) or bool(older and len(older.approved_item_ids) > 1 and not (parent and fits(older.approved_item_ids, parent)))
            if parent and ((older and not fits(older.approved_item_ids, parent))
                           or (links.get(row.pk) and not fits(links[row.pk], parent))):
                conflict = True
            if conflict:
                LicenseImportItemsModel.objects.filter(pk=row.pk).update(mapping_reapproval_required=True)
                row.mapping_reapproval_required = True
                ProductIntelAuditEvent.objects.create(
                    action="norm_import_mapping_conflict",
                    detail={"import_item_id": row.pk, "norm_id": norm_id, "item_ids": links.get(row.pk, []),
                            "norm_parent_id": getattr(parent, "pk", None)},
                )
            elif parent:
                _apply(row, parent, user=None, action="norm_import_mapping_inherited")
    return handled


def history(licence_id, source_id):
    if not LicenseImportItemsModel.objects.filter(pk=source_id, license_id=licence_id).exists():
        raise MatchValidationError("An import item does not belong to this licence.")
    return list(ProductIntelAuditEvent.objects.filter(
        action__startswith="norm_import_mapping_", detail__import_item_id=source_id,
    ).order_by("-pk").values("action", "detail", "created_on", "user__username")[:100])
