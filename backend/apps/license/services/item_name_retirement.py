"""Review and retire child Item Names without editing posted ledgers."""
from hashlib import sha256
from json import dumps

from django.db import transaction
from django.db.models import F, Q
from rest_framework.exceptions import ValidationError

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.cache_utils import invalidate_item_pivot_on_commit
from apps.license.models import LicenseImportItemsModel, LicenseItemPlan, ProductIntelAuditEvent
from apps.license.models.description_mapping import (
    ImportDescriptionMapping, ImportDescriptionMappingVersion, ImportItemNameOverride, SourceNameMapping,
)
from apps.license.services.item_group_attribution import load_parent_ids
from apps.license.services.product_intelligence import import_item_approval as approvals
from apps.license.services.product_intelligence.item_name_mapping import drop_counts_cache


# Historical audit and recommendation records can retain their reference. Active
# operational configuration needs its own owner-approved replacement.
BLOCKING_REFERENCES = {
    "core.ItemNameMerge.canonical", "license.LicenseExportItemModel.item",
    "license.SionPlanningRule.import_item", "license.SionPlanningUnitValueRow.import_item",
    "license.SionPlanningPercentageRow.import_item", "license.SionInputAliasConfig.output_item",
    "license.SionPlanningOutputMapping.output_item",
    "license.ProductAlias.item", "license.ProductMatchSelection.item",
}


def _dependencies(child):
    def ids(query):
        return sorted(set(query.values_list("pk", flat=True)))

    sources = LicenseImportItemsModel.objects.filter(items=child)
    plans = LicenseItemPlan.objects.filter(is_active=True, is_cancelled=False, is_deleted=False)
    direct = ids(sources)
    boe_rows = RowDetails.objects.filter(
        Q(attributed_sub_item=child) | Q(bill_of_entry__planning_target_item=child),
    )
    allotment_rows = AllotmentItems.objects.filter(
        Q(planning_target_item=child) | Q(allotment__planning_target_item=child) | Q(plan_line__item_name=child),
    )
    # Only a verified canonical parent plus an explicit child transaction/plan
    # qualifies. Direct child assignments are independent, including ambiguous co-links.
    used_sources = set(plans.filter(item_name=child).values_list("import_item_id", flat=True))
    used_sources.update(boe_rows.values_list("sr_number_id", flat=True))
    used_sources.update(allotment_rows.values_list("item_id", flat=True))
    linked_sources = LicenseImportItemsModel.objects.filter(pk__in=used_sources).select_related("hs_code")
    scoped = {
        pk for pk, parent in load_parent_ids(linked_sources).items()
        if parent == child.parent_id and pk not in direct
    }
    # An exact row override can verify that a redundant child link belongs
    # to the parent. The actual parent link and explicit child usage must also exist.
    explicit_parent = {
        override.import_item_id for override in ImportItemNameOverride.objects.filter(
            import_item_id__in=set(direct) & used_sources, import_item__items=child.parent_id,
        )
        if override.item_ids == [child.parent_id]
    }
    scoped |= explicit_parent
    others, historical = {}, {}
    for relation in child._meta.get_fields(include_hidden=True):
        if relation.auto_created and relation.one_to_many:
            key = f"{relation.related_model._meta.label}.{relation.field.name}"
            if key in {"core.ItemNameMergeSource.source", "license.ProductIdentificationConfirmation.planning_item"}:
                refs = ids(relation.related_model._base_manager.filter(**{relation.field.attname: child.pk}))
                if refs:
                    historical[key] = refs
            if key in BLOCKING_REFERENCES:
                rows = relation.related_model._base_manager.filter(**{relation.field.attname: child.pk})
                if any(field.name == "is_active" for field in rows.model._meta.fields):
                    rows = rows.filter(is_active=True)
                if key == "license.ProductMatchSelection.item":
                    rows = rows.filter(status=rows.model.APPROVED)
                refs = ids(rows)
                if refs:
                    others[key] = refs
    overrides = ImportItemNameOverride.objects.filter(item_ids__contains=[child.pk])
    return {
        "override_sources": sorted(set(overrides.values_list("import_item_id", flat=True))),
        "verified_parent_sources": sorted(scoped),
        "verified_child_links": sorted(explicit_parent),
        "current_source_links": approvals._current_links(direct),
        "independent_sources": sorted(set(direct) - explicit_parent),
        "open_plans": ids(plans.filter(Q(item_name=child) | Q(import_item_id__in=direct))),
        "unverified_plans": ids(plans.filter(item_name=child).exclude(import_item_id__in=scoped)),
        "historical": historical,
        "boes": sorted(set(boe_rows.values_list("bill_of_entry_id", flat=True)) - {None}
                       | set(ids(BillOfEntryModel.objects.filter(planning_target_item=child)))),
        "allotments": sorted(set(allotment_rows.values_list("allotment_id", flat=True)) - {None}
                             | set(ids(AllotmentModel.objects.filter(planning_target_item=child)))),
        "approvals": ids(approvals.A.objects.filter(is_active=True).filter(
            Q(item=child) | Q(additional_items=child),
        )),
        "description_mappings": ids(ImportDescriptionMapping.objects.filter(is_active=True, items=child)),
        "transaction_name_mappings": ids(SourceNameMapping.objects.filter(target=child, is_active=True)),
        "blocking": others,
    }


def _token(child, deps):
    return sha256(dumps([child.pk, child.parent_id, deps], sort_keys=True).encode()).hexdigest()


def preview_retirement(child):
    deps = _dependencies(child)
    independent = bool(deps["independent_sources"] or deps["approvals"] or deps["description_mappings"] or deps["unverified_plans"] or deps["override_sources"] or deps["transaction_name_mappings"])
    return {
        "item_id": child.pk, "item_name": child.name, "parent_id": child.parent_id,
        "parent_name": child.parent.name,
        "verified_parent_mappings": len(deps["verified_parent_sources"]),
        "independent_mappings": len(deps["independent_sources"]),
        "open_planning_rows": len(deps["open_plans"]),
        "posted_boe_references": len(deps["boes"]),
        "posted_allotment_references": len(deps["allotments"]),
        "other_dependent_references": len(deps["approvals"]) + len(deps["description_mappings"]) + len(deps["override_sources"])
        + len(deps["transaction_name_mappings"]) + sum(map(len, deps["blocking"].values())) + sum(map(len, deps["historical"].values())),
        "blocking_references": {key: len(value) for key, value in deps["blocking"].items()},
        "can_map_to_parent": not independent and not deps["blocking"] and child.parent.is_active and not child.parent.is_tombstone,
        "can_unmap": not deps["blocking"],
        "preview_token": _token(child, deps),
    }


def retire_child(child, *, choice, preview_token, user):
    """Caller holds the child and parent locks and the retirement transaction."""
    if choice not in ("map_to_parent", "unmap") or not child.parent_id:
        raise ValidationError({"detail": "Select a child Item Name and a deletion option."})
    deps = _dependencies(child)
    if preview_token != _token(child, deps):
        raise ValidationError({"detail": "Dependencies changed. Review the deletion preview again."})
    if deps["blocking"]:
        raise ValidationError({"detail": "Resolve the dependent configuration shown in the preview before deleting."})
    if choice == "map_to_parent" and (
        deps["independent_sources"] or deps["approvals"] or deps["description_mappings"]
        or deps["unverified_plans"] or deps["override_sources"] or deps["transaction_name_mappings"]
        or not child.parent.is_active or child.parent.is_tombstone
    ):
        raise ValidationError({"detail": "Resolve independent mappings or select an active parent before using this option."})
    records = []
    source_ids = deps["verified_child_links"]
    if choice == "unmap":
        source_ids = sorted(set(source_ids) | set(deps["independent_sources"]))
    if source_ids:
        sources = LicenseImportItemsModel.objects.filter(pk__in=source_ids)
        approvals.lock_licences(sources.values_list("license_id", flat=True))
        list(sources.select_for_update().order_by("pk"))
        if deps != _dependencies(child):
            raise ValidationError({"detail": "Dependencies changed. Review the deletion preview again."})
        links = approvals._current_links(source_ids)
        for source_id in source_ids:
            old = links[source_id]
            records.append({"id": source_id, "old_item_ids": old, "new_item_ids": [pk for pk in old if pk != child.pk]})
        LicenseImportItemsModel.items.through.objects.filter(
            licenseimportitemsmodel_id__in=source_ids, itemnamemodel_id=child.pk,
        ).delete()
        if choice == "unmap":
            unmapped = [record["id"] for record in records if not record["new_item_ids"]]
            sources.update(mapping_source_revision=F("mapping_source_revision") + 1)
            sources.filter(pk__in=unmapped).update(mapping_reapproval_required=True)
    if choice == "unmap":
        for override in ImportItemNameOverride.objects.select_for_update().filter(import_item_id__in=deps["override_sources"]):
            if child.pk not in override.item_ids:
                continue
            override.item_ids = [pk for pk in override.item_ids if pk != child.pk]
            if not override.item_ids:
                override.delete()
                continue
            override.updated_by = user
            override.save(update_fields=["item_ids", "updated_by", "updated_on"])
        _remove_saved_mappings(child, deps, user)
        SourceNameMapping.objects.filter(pk__in=deps["transaction_name_mappings"]).update(
            is_active=False, updated_by=user,
        )

    for plan in LicenseItemPlan.objects.select_for_update().filter(pk__in=deps["open_plans"]).order_by("pk"):
        plan.allocation_provenance = {
            **(plan.allocation_provenance or {}),
            "item_name_review": {"retired_item_id": child.pk, "parent_id": child.parent_id, "choice": choice},
        }
        plan.save(update_fields=["allocation_provenance", "modified_on"])
    ProductIntelAuditEvent.objects.create(
        action="item_name_child_retired", user=user,
        detail={"item_id": child.pk, "parent_id": child.parent_id, "choice": choice,
                "dependencies": deps, "counts": {key: len(value) for key, value in deps.items()},
                "mapping_changes": records},
    )
    invalidate_item_pivot_on_commit()
    transaction.on_commit(drop_counts_cache, robust=True)


def _remove_saved_mappings(child, deps, user):
    approval_model = approvals.A
    version_model = approvals.V
    for mapping in approval_model.objects.select_for_update(no_key=True).filter(pk__in=deps["approvals"]).order_by("pk"):
        old_ids = mapping.approved_item_ids
        other_ids = [pk for pk in old_ids if pk != child.pk]
        old_primary = mapping.item_id
        old_version = version_model.objects.filter(approval=mapping, version=mapping.version)
        if other_ids:
            mapping.item_id = old_primary if old_primary in other_ids else other_ids[0]
            mapping.additional_items.set(set(other_ids) - {mapping.item_id})
        else:
            mapping.is_active = False
        mapping.version += 1
        mapping.updated_by = user
        mapping.save()
        action = version_model.REVISE if other_ids else version_model.REVOKE
        detail = {"previous_item_ids": old_ids, "item_ids": other_ids, "retired_item_id": child.pk}
        result = dict(records=0, licences=0, applied=0, unchanged=0, overridden=0,
                      conflicts=0, unverified=0, mapping_change=None)
        version = approvals._version(mapping, action=action, user=user, previous_item_id=old_primary,
                                     previous_status=mapping.status, result=result, detail=detail)
        if other_ids:
            LicenseImportItemsModel.objects.filter(legacy_mapping_version__in=old_version).update(legacy_mapping_version=version)
        approvals._audit(mapping, version, result, user=user, action=action, extra=detail)
    for mapping in ImportDescriptionMapping.objects.select_for_update().filter(pk__in=deps["description_mappings"]).order_by("pk"):
        old_ids = sorted(mapping.items.values_list("pk", flat=True))
        other_ids = [pk for pk in old_ids if pk != child.pk]
        mapping.items.set(other_ids)
        mapping.version += 1
        mapping.is_active = bool(other_ids)
        mapping.updated_by = user
        mapping.save()
        ImportDescriptionMappingVersion.objects.create(
            mapping=mapping, version=mapping.version, action=ImportDescriptionMappingVersion.REPLACE,
            item_ids=other_ids, previous_item_ids=old_ids, user=user,
        )
