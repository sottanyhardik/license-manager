"""Canonical Item Name resolution for the Item Pivot presentation."""
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Exists, OuterRef

from apps.core.models import ItemNameModel, ItemNameNormMembership
from apps.license.models import ImportItemNameOverride, LicenseImportItemsModel
from apps.license.services.product_intelligence import import_item_approval as approval


@dataclass(frozen=True)
class SourceNames:
    ids: frozenset[int]
    unique: bool
    reason: str = ""
    source: str = ""  # which precedence tier decided (additive; "" = legacy/none)


@dataclass(frozen=True)
class ReportingIdentities:
    sources: dict[int, SourceNames]
    names: dict[int, str]


def group_children() -> dict[int, set[int]]:
    """Active planning-group parent Item Name id -> its member Item Name ids (norm-scoped child memberships)."""
    from apps.core.models import ItemNameChildMembership

    out: dict[int, set[int]] = {}
    for parent_id, product_id in ItemNameChildMembership.objects.filter(
        is_active=True, norm_parent__is_active=True,
    ).values_list("norm_parent__parent_id", "product_id"):
        out.setdefault(parent_id, set()).add(product_id)
    # A Split-by-% rule links one source line to every share's Item Name: the largest share is the line's identity.
    from apps.license.models import SionPlanningRule

    for rule in SionPlanningRule.objects.filter(is_active=True, strategy="SPLIT_BY_PERCENT").prefetch_related("percentage_rows"):
        rows = sorted((r for r in rule.percentage_rows.all() if r.import_item_id), key=lambda r: (-r.percentage, r.priority, r.pk))
        if len(rows) > 1:
            out.setdefault(rows[0].import_item_id, set()).update(r.import_item_id for r in rows[1:])
    return out


def group_percentages() -> dict[int, dict[int, Decimal]]:
    """Split-by-% parent (largest share) Item Name id -> {share Item Name id: percentage}; display of the split only."""
    from apps.license.models import SionPlanningRule

    out: dict[int, dict[int, Decimal]] = {}
    for rule in SionPlanningRule.objects.filter(is_active=True, strategy="SPLIT_BY_PERCENT").prefetch_related("percentage_rows"):
        rows = sorted((r for r in rule.percentage_rows.all() if r.import_item_id), key=lambda r: (-r.percentage, r.priority, r.pk))
        if len(rows) > 1:
            out.setdefault(rows[0].import_item_id, {}).update({r.import_item_id: r.percentage for r in rows})
    return out


def collapse_group(ids, children) -> frozenset:
    """A source linked to a planning group's parent AND members is one identity: the parent (members roll up into it)."""
    ids = frozenset(ids)
    for parent in ids:
        if len(ids) > 1 and ids - {parent} <= children.get(parent, set()):
            return frozenset({parent})
    return ids


def load_reporting_identities(licences):
    visible_sources = {item.pk: item for licence in licences for item in licence.import_license.all()}
    sources = list(
        LicenseImportItemsModel.objects.filter(pk__in=visible_sources).select_related("hs_code").only(
            "description", "hs_code__hs_code", "license_id", "mapping_reapproval_required", "legacy_mapping_version_id", "confirmed_norm_parent_id",
        ).order_by()
    )
    scoped_names = {pk: {name.pk for name in item.items.all()} for pk, item in visible_sources.items()}
    return load_source_identities(sources, scoped_names=scoped_names)


def load_source_identities(sources, *, scoped_names=None):
    """Resolve current approvals, overrides and verified legacy canonical links."""
    sources = list(sources)
    links = approval._current_links(source.pk for source in sources)
    applicable = approval.coverage(sources)
    valid = approval.valid_links(applicable, licence_ids={source.pk: source.license_id for source in sources})
    overrides = dict(ImportItemNameOverride.objects.filter(import_item_id__in=[source.pk for source in sources])
                     .values_list("import_item_id", "item_ids"))
    ids = {pk for names in links.values() for pk in names}
    norm_links = ItemNameModel.norms.through.objects.filter(itemnamemodel_id=OuterRef("pk"))
    masters = list(ItemNameModel.objects.filter(pk__in=ids, is_active=True)
                   .annotate(has_norms=Exists(norm_links)).values_list("pk", "name", "sion_norm_class_id", "has_norms"))
    names = {pk: name for pk, name, _, _ in masters}
    active_ids = frozenset(names)
    unrestricted = {pk for pk, _, norm, has_norms in masters if not norm and not has_norms}
    if scoped_names is None:
        from apps.license.services.product_intelligence import description_mapping as mapping

        norm_names = mapping._legit_sions(ItemNameModel.objects.filter(pk__in=ids)
                                          .select_related("sion_norm_class").prefetch_related("norms"))
        licence_sions = mapping._licence_sions(source.license_id for source in sources)
        scoped_names = {
            source.pk: {
                name_id for name_id in links.get(source.pk, ())
                if not licence_sions.get(source.license_id)
                or licence_sions[source.license_id] & (norm_names.get(name_id) or set())
            }
            for source in sources
        }
    norm_parents = ItemNameNormMembership.objects.filter(
        pk__in={source.confirmed_norm_parent_id for source in sources if source.confirmed_norm_parent_id},
        is_active=True, norm__is_active=True, parent__is_active=True, parent__is_tombstone=False,
    ).values_list("pk", "parent_id", "norm__norm_class")
    configured = {pk: (parent, norm) for pk, parent, norm in norm_parents}
    if configured:
        from apps.license.services.product_intelligence import description_mapping as mapping

        confirmed_licence_norms = mapping._licence_sions(
            source.license_id for source in sources if source.confirmed_norm_parent_id
        )
    resolved = {}
    for source in sources:
        pk = source.pk
        linked = frozenset(links.get(pk, ()))
        if source.mapping_reapproval_required:
            resolved[pk] = SourceNames(frozenset(), False, "approval_requires_review", "REAPPROVAL")
        elif source.confirmed_norm_parent_id:
            parent_id, norm = configured.get(source.confirmed_norm_parent_id, (None, None))
            allowed = confirmed_licence_norms.get(source.license_id, ()) if configured else ()
            verified = linked == {parent_id} and parent_id in active_ids and (not allowed or norm in allowed)
            resolved[pk] = SourceNames(linked if verified else frozenset(), verified,
                                       "" if verified else "norm_parent_requires_review", "NORM_APPROVAL")
        elif pk in overrides:
            confirmed = linked & active_ids if linked == set(overrides[pk]) else frozenset()
            resolved[pk] = SourceNames(confirmed, len(confirmed) == len(linked) == 1, "override_requires_review" if linked else "no_item_name", "ROW_OVERRIDE")
        elif pk in applicable:
            confirmed = frozenset(valid[pk].approved_item_ids) if pk in valid else frozenset()
            resolved[pk] = SourceNames(confirmed, len(confirmed) == 1, "approval_requires_review" if not confirmed else "ambiguous_item_name", "APPROVAL")
        else:
            # Legacy sources can have direct canonical links. A report-scoped
            # prefetch may hide other links, so the raw count controls uniqueness.
            scoped = scoped_names.get(pk, set())
            eligible = linked & (scoped | unrestricted) & active_ids
            reason = "no_item_name" if not linked else "item_name_not_valid_for_norm" if not eligible else "ambiguous_item_name"
            resolved[pk] = SourceNames(eligible, len(eligible) == len(linked) == 1, reason, "LEGACY_LINK")
    children = group_children()
    for pk, names_ in list(resolved.items()):
        if not names_.unique and len(names_.ids) > 1 and not names_.reason.endswith("requires_review"):
            one = collapse_group(names_.ids, children)
            if len(one) == 1:
                resolved[pk] = SourceNames(one, True, "", names_.source)
    return ReportingIdentities(resolved, names)
