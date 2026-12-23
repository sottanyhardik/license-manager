"""Global Description + HSN -> Item Name approvals for licence import items (owner amendment 2026-11-20).

An approval is keyed by the original description and trimmed HSN. Normalized
descriptions support search and legacy-key lookup; they do not expand propagation.
Approvals replace the Item Name links of eligible matching source rows:

* ``USER_APPROVED``: one existing, active Item Name; ``USER_APPROVED_CLEAR``: deliberately no Item Name.
* Precedence, highest first: row override (``ImportItemNameOverride``, a one-record exception) > this approval > saved
  description-only mapping (``ImportDescriptionMapping``) > every automatic writer. Automatic writers consult
  ``protected_import_item_ids`` / ``approval_for`` and never touch a covered record.
* A record whose Item Name is blocked by ``description_mapping._conflict`` (SION / HSN chapter) is left unchanged and
  reported; a "Not verified" note never blocks (owner HSN/SION policy).
* Classification only: quantity, CIF, debits and balances are never written. ``record_change`` is called BEFORE the first
  link is written; every change is versioned (``ImportItemMappingApprovalVersion``), audited and re-plans each licence.
"""
from __future__ import annotations

from collections import defaultdict

from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.models import CharField, F, Func, Q, Value

from apps.core.cache_utils import invalidate_cache
from apps.core.models import ItemNameModel, SionNormClassModel
from apps.license.models import (
    ImportItemMappingApproval, ImportItemMappingApprovalVersion, ImportItemNameOverride, LicenseDetailsModel,
    LicenseImportItemsModel, MappingChange,
    ProductIntelAuditEvent,
)
from apps.license.services.product_intelligence import description_mapping as dm
from apps.license.services.product_matching import MatchValidationError

class _HsnTrim(Func):
    """SQL twin of ``dm.norm_hsn``: BTRIM(code, HSN_WS) — strips exactly the characters Python strips."""

    function = "BTRIM"
    output_field = CharField()

    def __init__(self, expression):
        super().__init__(expression, Value(dm.HSN_WS))


A = ImportItemMappingApproval
V = ImportItemMappingApprovalVersion
MAX_HSN = 20
PREVIEW_LICENCES = 10
AUDIT_ACTION = "import_item_approval"
REFUSAL = "{n} record(s) have an approved Description + HSN mapping — revise it in Licence Detail → Import Items"


class ApprovalConcurrencyError(Exception):
    """The approval changed since the user loaded it (HTTP 409)."""

    def __init__(self, version: int, approval_id: int | None = None, import_item_ids=None):
        self.version, self.approval_id, self.import_item_ids = version, approval_id, sorted(import_item_ids or [])
        super().__init__("These records changed since you loaded them — reload and try again: " + ", ".join(map(str, self.import_item_ids))
                         if self.import_item_ids else f"This approved mapping was changed by someone else (now version {version}) — reload and try again")


# --- identity ---------------------------------------------------------------------------------------------------------

def _hsn(record) -> str:
    return dm.norm_hsn(record.hs_code.hs_code if record.hs_code_id else "")


def exact_hash(description: str) -> str:
    # Namespace exact decisions separately from existing normalized keys.
    return dm.key_hash("exact:" + description)


def identity_hashes(description: str | None) -> set[str]:
    key = dm.description_key(description)
    return {exact_hash(description), dm.key_hash(key)} if key else set()


def combination(record) -> tuple[str, str, str] | None:
    """``(description_key, key_hash, hsn)`` of an import item, or None when its description is blank (never mappable)."""
    key = dm.description_key(record.description)
    if not key:
        return None
    return key, exact_hash(record.description), _hsn(record)


def clean_hsn(hsn) -> str:
    hsn = dm.norm_hsn(hsn)
    if len(hsn) > MAX_HSN:
        raise MatchValidationError(f"HSN codes are at most {MAX_HSN} characters")
    return hsn


def _identity(description, hsn) -> tuple[str, str, str]:
    if len(description or "") > dm.MAX_DESCRIPTION:
        raise MatchValidationError(f"Descriptions are at most {dm.MAX_DESCRIPTION} characters")
    key = dm.description_key(description)
    if not key:
        raise MatchValidationError("A description is required — a blank description cannot be mapped globally")
    return key, exact_hash(description), clean_hsn(hsn)


def _hsn_qs(hsn: str):
    qs = LicenseImportItemsModel.objects.exclude(description__isnull=True).exclude(description="").annotate(_hsn=_HsnTrim("hs_code__hs_code"))
    return qs.filter(Q(hs_code__isnull=True) | Q(_hsn="")) if not hsn else qs.filter(_hsn=hsn)


MAX_RECORDS = 5000  # records one approval may change in one transaction


def _matching_records(description, hsn):
    return _hsn_qs(hsn).filter(description=description)


def lock_licences(ids):
    """Use the licence form's lock order before updating its import records."""
    list(LicenseDetailsModel.objects.filter(pk__in=ids).select_for_update().order_by("pk").values_list("pk", flat=True))


def lock_matching_licences(identities):
    query = Q(pk__in=[])
    for description, hsn in identities:
        query |= Q(pk__in=_matching_records(description, hsn).order_by().values("pk"))
    ids = LicenseImportItemsModel.objects.filter(query).order_by().values_list("license_id", flat=True).distinct()
    lock_licences(list(ids))


def records_for(description: str, hsn: str, *, lock: bool = False) -> list:
    """Fetch rows by indexed original description and verify the exact HSN."""
    qs = _matching_records(description, hsn)
    if lock:
        qs = qs.select_for_update(no_key=True, of=("self",))
    return list(qs.select_related("hs_code", "license").order_by("pk"))


def decisions_for(identities, *, active_only=True):
    """Resolve exact originals, including decisions stored under a legacy normalized hash."""
    identities = set(identities)
    hashes = {key for description, _ in identities for key in identity_hashes(description)}
    if not hashes:
        return {}
    qs = A.objects.filter(key_hash__in=hashes)
    if active_only:
        qs = qs.filter(is_active=True)
    found = {}
    for approval in qs.select_related("item", "updated_by").prefetch_related("additional_items"):
        identity = (approval.description, approval.hsn_code)
        if identity in identities and (identity not in found or approval.key_hash == exact_hash(approval.description)):
            found[identity] = approval
    return found


# --- protection helpers (used by every writer) -------------------------------------------------------------------------

def legacy_decisions(version_ids):
    """Preserve prior applicability only for sources captured by the migration."""
    version_ids = set(version_ids) - {None}
    if not version_ids:
        return {}
    versions = V.objects.filter(pk__in=version_ids, version=F("approval__version"), approval__is_active=True)
    return {
        version.pk: version.approval
        for version in versions.select_related("approval__item", "approval__updated_by")
        .prefetch_related("approval__additional_items")
    }


def coverage(records, *, include_legacy=True) -> dict[int, ImportItemMappingApproval]:
    """Active registry decisions for the source identities, including pending reapproval."""
    records = list(records)
    identities = {r.pk: (r.description, _hsn(r)) for r in records if r.description}
    found = decisions_for(identities.values())
    result = {pk: found[identity] for pk, identity in identities.items() if identity in found}
    if include_legacy:
        legacy_ids = {r.pk: r.legacy_mapping_version_id for r in records if r.legacy_mapping_version_id}
        legacy = legacy_decisions(legacy_ids.values())
        result.update({pk: legacy[version] for pk, version in legacy_ids.items()
                       if version in legacy and legacy[version].hsn_code == identities.get(pk, ("", None))[1]
                       and (legacy[version].item_id or pk not in result)})
    return result


def valid_coverage(records, *, include_clears=False) -> dict[int, ImportItemMappingApproval]:
    """Effective approvals for linked records, excluding overrides and stale assignments."""
    records = [r for r in records if not r.mapping_reapproval_required]
    return valid_links(coverage(records), include_clears=include_clears,
                       licence_ids={r.pk: r.license_id for r in records})


def valid_links(found, *, include_clears=False, licence_ids=None):
    if not found:
        return {}
    links = _current_links(found)
    overridden = set(ImportItemNameOverride.objects.filter(import_item_id__in=found)
                     .values_list("import_item_id", flat=True))
    decisions = {a.pk: a for a in found.values()}
    names = {a.pk: (a.item, *a.additional_items.all()) if a.item_id else () for a in decisions.values()}
    selections = {pk: sorted(item.pk for item in items) for pk, items in names.items()}
    items = {item.pk: item for selection in names.values() for item in selection}
    sions = dm._licence_sions(licence_ids[pk] for pk in found) if licence_ids else {}
    norms = (dm._legit_sions(ItemNameModel.objects.filter(pk__in=items).select_related("sion_norm_class")
                            .prefetch_related("norms")) if sions else {})

    def applicable(pk, approval):
        if pk in overridden or selections[approval.pk] != links.get(pk, []):
            return False
        if not approval.item_id:
            return include_clears
        allowed = sions.get(licence_ids[pk], set()) if sions else set()
        return all(item.is_active and (not allowed or not norms.get(item.pk) or allowed & norms[item.pk])
                   for item in names[approval.pk])

    return {pk: approval for pk, approval in found.items() if applicable(pk, approval)}


def invalidate_source_edit(instance, update_fields) -> bool:
    """Keep source revisions monotonic, and retire only this record's old applicability."""
    prior = (LicenseImportItemsModel.objects.select_for_update(no_key=True, of=("self",)).select_related("hs_code")
             .filter(pk=instance.pk).first())
    if prior is None:
        return False
    instance.mapping_source_revision = prior.mapping_source_revision
    instance.mapping_reapproval_required = prior.mapping_reapproval_required
    instance.legacy_mapping_version_id = prior.legacy_mapping_version_id
    instance.confirmed_norm_parent_id = prior.confirmed_norm_parent_id

    description = instance.description if update_fields is None or "description" in update_fields else prior.description
    hsn = _hsn(instance) if update_fields is None or {"hs_code", "hs_code_id"}.intersection(update_fields) else _hsn(prior)
    licence = instance.license_id if update_fields is None or {"license", "license_id"}.intersection(update_fields) else prior.license_id
    if (description, hsn, licence) == (prior.description, _hsn(prior), prior.license_id):
        return False

    instance.mapping_source_revision += 1
    previous = coverage([prior]).get(prior.pk)
    instance.legacy_mapping_version_id = None
    instance.confirmed_norm_parent_id = None
    if not prior.confirmed_norm_parent_id and not prior.mapping_reapproval_required and not dm.description_key(prior.description):
        return True
    instance.mapping_reapproval_required = True
    previous_links = _current_links([prior.pk]).get(prior.pk, [])
    if (previous or prior.confirmed_norm_parent_id) and previous_links and not ImportItemNameOverride.objects.filter(import_item_id=prior.pk).exists():
        prior.items.clear()
        if getattr(instance, "_prefetched_objects_cache", None):
            instance._prefetched_objects_cache.pop("items", None)
    action = "import_item_approval_invalidated" if previous or prior.mapping_reapproval_required else "import_item_reapproval_required"
    ProductIntelAuditEvent.objects.create(action=action, detail={
        "import_item_id": prior.pk, "source_revision": instance.mapping_source_revision,
        "previous": {"description": prior.description, "hsn_code": _hsn(prior), "licence_id": prior.license_id},
        "current": {"description": description, "hsn_code": hsn, "licence_id": licence},
        "previous_approval_id": previous.pk if previous else None,
        "previous_approval_version": previous.version if previous else None,
        "previous_item_ids": previous_links,
    })
    return True


def lock_identities(identities):
    """Serialize new decisions before any writer can acquire related row locks."""
    keys = sorted({
        int.from_bytes(bytes.fromhex(dm.key_hash(key + ":" + hsn)[:16]), signed=True)
        for key, hsn in identities
    })
    if keys:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(key) FROM unnest(%s::bigint[]) AS key ORDER BY key",
                [keys],
            )


def lock_approvals(hashes, *, include_inactive=False) -> None:
    """Lock the active approval rows of these key hashes (pk order) — taken BEFORE any record lock so every writer follows the
    approve() order (approval row, then records) and cannot deadlock with it."""
    hashes = sorted(set(hashes))
    if hashes:
        qs = A.objects.select_for_update(no_key=True).filter(key_hash__in=hashes)
        if not include_inactive:
            qs = qs.filter(is_active=True)
        list(qs.order_by("pk").values_list("pk", flat=True))


def approval_for(record) -> ImportItemMappingApproval | None:
    return None if record.mapping_reapproval_required else coverage([record]).get(record.pk)


def protected_import_item_ids(ids) -> dict[int, str]:
    """import item id -> why automatic writers must skip it: ``override`` (row override) / ``approved`` / ``cleared``."""
    ids = list(ids or [])
    if not ids:
        return {}
    out: dict[int, str] = {}
    records = list(LicenseImportItemsModel.objects.filter(pk__in=ids).select_related("hs_code"))
    for pk, approval in coverage(records).items():
        out[pk] = "approved" if approval.status == A.USER_APPROVED and approval.item_id else "cleared"
    for record in records:
        if record.confirmed_norm_parent_id:
            out[record.pk] = "norm_approval"
        if record.mapping_reapproval_required:
            out[record.pk] = "reapproval"
    for pk in ImportItemNameOverride.objects.filter(import_item_id__in=ids).values_list("import_item_id", flat=True):
        out[pk] = "override"
    return out


def unprotected(ids) -> list[int]:
    """``ids`` without the protected ones (for automatic writers that work on id lists)."""
    ids = list(ids or [])
    blocked = protected_import_item_ids(ids)
    return [i for i in ids if i not in blocked]


def refusal(n: int) -> str:
    return REFUSAL.format(n=n)


# --- stats ------------------------------------------------------------------------------------------------------------

def _members(approvals) -> tuple[dict[int, list[int]], dict[int, set[int]]]:
    """approval id -> record pks / licence ids, in bulk (one scan limited to the approvals' HSN codes)."""
    wanted = {(a.description, a.hsn_code): a.pk for a in approvals}
    hsns = {a.hsn_code for a in approvals}
    q = Q()
    if "" in hsns:
        q |= Q(hs_code__isnull=True) | Q(_hsn="")
    if hsns - {""}:
        q |= Q(_hsn__in=hsns - {""})
    rows = (LicenseImportItemsModel.objects.exclude(description__isnull=True).exclude(description="").annotate(_hsn=_HsnTrim("hs_code__hs_code"))
            .filter(q, description__in={a.description for a in approvals}).values_list("pk", "description", "_hsn", "license_id"))
    pks: dict[int, list[int]] = defaultdict(list)
    lic: dict[int, set[int]] = defaultdict(set)
    for pk, desc, hsn, lic_id in rows:
        aid = wanted.get((desc, hsn or ""))
        if aid is not None:
            pks[aid].append(pk)
            lic[aid].add(lic_id)
    return pks, lic


def _conflict_counts(approvals, pks, over) -> dict[int, int]:
    """approval id -> records it could not link because of a SION / HSN-chapter conflict (links left unchanged). Bulk: a fixed
    number of queries however many approvals / records (one links query, one records query, one chapters query)."""
    out = {a.pk: 0 for a in approvals}
    live = [a for a in approvals if a.is_active and a.item_id and pks.get(a.pk)]
    if not live:
        return out
    links = _current_links([p for a in live for p in pks[a.pk] if p not in over])
    selected = {a.pk: a.approved_item_ids for a in live}
    todo = {a.pk: [p for p in pks[a.pk] if p not in over and links.get(p, []) != selected[a.pk]] for a in live}
    live = [a for a in live if todo[a.pk]]
    if not live:
        return out
    items = {i.pk: i for i in ItemNameModel.objects.prefetch_related("norms").select_related("sion_norm_class").filter(pk__in={item_id for a in live for item_id in selected[a.pk]})}
    recs = {r.pk: r for r in LicenseImportItemsModel.objects.filter(pk__in={p for a in live for p in todo[a.pk]}).select_related("hs_code")}
    sions = dm._licence_sions(r.license_id for r in recs.values())
    legit = dm._legit_sions(items.values())
    history: dict[int, list[tuple[int, str]]] = defaultdict(list)  # item id -> [(record id, HSN chapter)]
    for name_id, rid, hsn in (LicenseImportItemsModel.items.through.objects.filter(itemnamemodel_id__in=list(items))
                              .values_list("itemnamemodel_id", "licenseimportitemsmodel_id", "licenseimportitemsmodel__hs_code__hs_code")):
        if hsn:
            history[name_id].append((rid, str(hsn)[:2]))
    for a in live:
        mine = set(todo[a.pk])  # the records being mapped never vouch for themselves (same rule as dm._chapters)
        chapters = {item_id: {ch for rid, ch in history.get(item_id, []) if rid not in mine} for item_id in selected[a.pk]}
        out[a.pk] = sum(1 for p in todo[a.pk] if dm._conflict(recs[p], [items[item_id] for item_id in selected[a.pk]], legit, chapters, sions)[0])
    return out


def stats_for(approvals) -> dict[int, dict]:
    """approval id -> {records, licences, overridden, conflicts}, computed in bulk."""
    approvals = list(approvals)
    if not approvals:
        return {}
    pks, lic = _members(approvals)
    every = [p for v in pks.values() for p in v]
    over = set(ImportItemNameOverride.objects.filter(import_item_id__in=every).values_list("import_item_id", flat=True)) if every else set()
    conflicts = _conflict_counts(approvals, pks, over)
    return {a.pk: {"records": len(pks.get(a.pk, [])), "licences": len(lic.get(a.pk, set())), "conflicts": conflicts[a.pk],
                   "overridden": sum(1 for p in pks.get(a.pk, []) if p in over)} for a in approvals}


def all_protected_import_item_ids() -> set[int]:
    """Every record decided by a row override or an active approval / clear (bulk management commands)."""
    approvals = list(A.objects.filter(is_active=True))
    pks, _ = _members(approvals) if approvals else ({}, {})
    return (
        {p for v in pks.values() for p in v}
        | set(ImportItemNameOverride.objects.values_list("import_item_id", flat=True))
        | set(LicenseImportItemsModel.objects.filter(
            Q(mapping_reapproval_required=True) | Q(legacy_mapping_version__approval__is_active=True,
                                                   legacy_mapping_version__version=F("legacy_mapping_version__approval__version")),
        ).values_list("pk", flat=True))
    )


def serialise(a: ImportItemMappingApproval, stats: dict | None = None) -> dict:
    out = {"id": a.pk, "description": a.description, "hsn_code": a.hsn_code, "status": a.status, "version": a.version, "is_active": a.is_active,
           "source": a.source, "item": {"id": a.item_id, "name": a.item.name} if a.item_id else None,
           "updated_by": getattr(a.updated_by, "username", None), "updated_on": a.updated_on.isoformat() if a.updated_on else None}
    out["items"] = ([{"id": a.item_id, "name": a.item.name}] if a.item_id else []) + [
        {"id": item.pk, "name": item.name} for item in a.additional_items.all()
    ]
    if stats is not None:
        out.update({"records": stats["records"], "licences": stats["licences"], "overridden": stats["overridden"],
                    "conflicts": stats["conflicts"]})
    return out


# --- preview ----------------------------------------------------------------------------------------------------------

def preview(*, description, hsn) -> dict:
    _, _, hsn = _identity(description, hsn)
    records = records_for(description, hsn)
    over = set(ImportItemNameOverride.objects.filter(import_item_id__in=[r.pk for r in records]).values_list("import_item_id", flat=True))
    sets: dict[str, int] = defaultdict(int)
    for r in records:
        # Display key: the record's current Item Names ("" = Not Mapped), e.g. {"ZINC": 30, "": 7} — names, never id lists.
        sets[" + ".join(sorted(i.name for i in r.items.all()))] += 1
    numbers = sorted({r.license.license_number or "" for r in records})
    return {"records": len(records), "licences": len({r.license_id for r in records}), "overridden": len(over),
            "licence_numbers": numbers[:PREVIEW_LICENCES], "current_item_sets": dict(sets)}


# --- apply ------------------------------------------------------------------------------------------------------------

def _current_links(pks) -> dict[int, list[int]]:
    """record pk -> sorted Item Name ids, one query (the through table; no per-record prefetch needed)."""
    out: dict[int, list[int]] = defaultdict(list)
    pks = list(pks)
    if pks:
        for rid, nid in (LicenseImportItemsModel.items.through.objects.filter(licenseimportitemsmodel_id__in=pks)
                         .order_by("itemnamemodel_id").values_list("licenseimportitemsmodel_id", "itemnamemodel_id")):
            out[rid].append(nid)
    return out


def _skipped_source_reason(source_id) -> str:
    """Why a description approval wrote nothing for this source line (it is skipped, never silently 'protected')."""
    from apps.license.services.norm_import_mapping import configured_source_ids

    record = LicenseImportItemsModel.objects.filter(pk=source_id).first()
    if record is not None and ImportItemNameOverride.objects.filter(import_item_id=source_id).exists():
        return "The source has a protected row override (Licence detail → Import Items); change it there."
    if record is not None and source_id in configured_source_ids([record]):
        return ("This licence's norm is governed by planning groups, so its lines are mapped through the norm workflow "
                "(confirm the line's norm parent) or by a planning rule, not by a description approval.")
    if record is not None and record.mapping_reapproval_required:
        return "This source line is waiting for re-approval; re-approve it first."
    return "Nothing was changed for this source line."


def _apply_records(approval: ImportItemMappingApproval, records: list, *, user, plan_impact: bool = True, change_detail: dict | None = None, extend_sion=False, confirm_ids=(), allow_new_hsn_chapter=False, norm_override=False) -> dict:
    """REPLACE the records' links with the approval's (one Item Name, or none). Caller holds the transaction and has locked
    the approval then the records. Overridden records are skipped; conflicting records are left unchanged and reported."""
    from apps.license.services.product_intelligence.propagation import record_change
    from apps.license.services.replan_requests import mark_mapping_replans

    from apps.license.services.norm_import_mapping import configured_source_ids

    all_records = records
    configured = configured_source_ids(records, confirmed_only=norm_override)
    overridden_ids = set(ImportItemNameOverride.objects.filter(import_item_id__in=[r.pk for r in records]).values_list("import_item_id", flat=True))
    confirm_ids = set(confirm_ids)
    records = [r for r in records if r.pk not in configured and r.pk not in overridden_ids
               and (not r.mapping_reapproval_required or r.pk in confirm_ids)]
    ids = approval.approved_item_ids
    current_links = _current_links([r.pk for r in records])
    legacy = legacy_decisions(r.legacy_mapping_version_id for r in records)
    to_link, conflicts, unchanged, unverified = [], [], 0, 0
    if extend_sion or confirm_ids or any(current_links.get(r.pk, []) != ids for r in records):
        items = list(ItemNameModel.objects.prefetch_related("norms").select_related("sion_norm_class").filter(pk__in=ids))
        legit = dm._legit_sions(items)
        chapters = dm._chapters(ids, [r.pk for r in records]) if items else {}
        sions = dm._licence_sions(r.license_id for r in records) if items else {}
        for r in records:
            reason, note = dm._conflict(r, items, legit, chapters, sions, check_sion=not extend_sion,
                                        check_hsn_chapter=not allow_new_hsn_chapter) if items else ("", "")
            current = current_links.get(r.pk, [])
            historic = legacy.get(r.legacy_mapping_version_id)
            if historic and historic.item_id and historic.hsn_code == approval.hsn_code and historic.approved_item_ids != ids:
                reason = "This source has a protected earlier Item Name approval."
            if reason:
                conflicts.append((r, reason))
                continue
            if note:
                unverified += 1
            if current == ids:
                unchanged += 1
            else:
                to_link.append((r, current))
    else:
        unchanged = len(records)
    added_sions = set()
    if extend_sion and ids:
        conflicting = {row.pk for row, _ in conflicts}
        required_sions = {code for row in records if row.pk not in conflicting for code in sions.get(row.license_id, ())}
        for item in ItemNameModel.objects.select_for_update(of=("self",)).select_related("sion_norm_class").filter(pk__in=ids).order_by("pk"):
            existing = set(item.norms.values_list("norm_class", flat=True))
            legacy = {item.sion_norm_class.norm_class} if not existing and item.sion_norm_class_id else set()
            missing = required_sions - existing - legacy
            if missing:
                norm_ids = list(SionNormClassModel.objects.filter(norm_class__in=missing).values_list("pk", flat=True))
                if legacy:
                    norm_ids.append(item.sion_norm_class_id)
                try:
                    item.norms.add(*norm_ids)
                except ValidationError as exc:
                    raise MatchValidationError(" ".join(exc.messages)) from exc
                added_sions.update(missing)
    added_sions = sorted(added_sions)
    change = None
    if to_link:
        change = record_change(kind=MappingChange.IMPORT_ITEM_APPROVAL, user=user, source_model="license.ImportItemMappingApproval",
                               source_refs=[approval.pk], import_item_ids=[r.pk for r, _ in to_link],
                               detail={**(change_detail or {}), "approval": approval.pk, "version": approval.version, "item_id": approval.item_id, "item_ids": ids,
                                       "status": approval.status, "added_sions": added_sions, "records": [{"import_item_id": r.pk, "previous": prev, "new": ids} for r, prev in to_link]},
                               plan_impact=plan_impact)
        # The regular M2M signal also requests planning. One request per
        # affected licence below covers the entire atomic classification change.
        through = LicenseImportItemsModel.items.through
        through.objects.filter(licenseimportitemsmodel_id__in=[r.pk for r, _ in to_link]).delete()
        through.objects.bulk_create([
            through(licenseimportitemsmodel_id=row.pk, itemnamemodel_id=item_name_id)
            for row, _ in to_link for item_name_id in ids
        ], batch_size=1000)
        mark_mapping_replans({row.license_id for row, _ in to_link}, mapping_change_id=change.pk)
    conflicted_ids = {r.pk for r, _ in conflicts}
    accepted = [r for r in records if r.pk not in conflicted_ids]
    reapproved = [r.pk for r in accepted if r.mapping_reapproval_required]
    if reapproved:
        LicenseImportItemsModel.objects.filter(pk__in=reapproved).update(mapping_reapproval_required=False)
    conflict_licences = sorted({(r.license_id, r.license.license_number) for r, _ in conflicts}, key=lambda x: (x[1] or "", x[0]))
    return {
        "records": len(all_records), "licences": len({r.license_id for r in all_records}), "applied": len(to_link), "unchanged": unchanged,
        "overridden": len(overridden_ids), "conflicts": len(conflicts), "unverified": unverified, "mapping_change": change.pk if change else None,
        "applied_ids": [r.pk for r, _ in to_link], "added_sions": added_sions,
        "affected_record_ids": [r.pk for r in accepted], "reapproved_ids": reapproved,
        "conflict_details": [{"import_item_id": r.pk, "license_id": r.license_id, "license_number": r.license.license_number, "reason": reason}
                             for r, reason in conflicts[:50]],
        "conflict_licences": [{"id": lic, "license_number": number} for lic, number in conflict_licences]}


def _version(approval, *, action, user, previous_item_id, previous_status, result, detail=None) -> ImportItemMappingApprovalVersion:
    return V.objects.create(approval=approval, version=approval.version, action=action, item_id=approval.item_id, previous_item_id=previous_item_id,
                            previous_status=previous_status, status=approval.status if approval.is_active else "REVOKED", records=result["records"],
                            licences=result["licences"], mapping_change_id=result["mapping_change"], user=user,
                            detail={"applied": result["applied"], "unchanged": result["unchanged"], "overridden": result["overridden"],
                                    "conflicts": result["conflicts"], "unverified": result["unverified"], **(detail or {})})


def _audit(approval, version, result, *, user, action, extra=None):
    ProductIntelAuditEvent.objects.create(action=AUDIT_ACTION, user=user, detail={
        "approval": approval.pk, "version": approval.version, "action": action, "key": approval.description_key[:300], "hsn_code": approval.hsn_code,
        "item_id": approval.item_id, "status": approval.status, "records": result["records"], "licences": result["licences"],
        "applied": result["applied"], "conflicts": result["conflicts"], "overridden": result["overridden"],
        "mapping_change": result["mapping_change"], "version_id": version.pk if version else None, **(extra or {})})
    transaction.on_commit(lambda: invalidate_cache("view:item_pivot*"), robust=True)


def _result(approval, action, result) -> dict:
    return {"approval": serialise(approval), "action": action, **{k: result[k] for k in (
        "records", "licences", "applied", "unchanged", "overridden", "conflicts", "conflict_details", "conflict_licences", "mapping_change", "applied_ids", "added_sions", "affected_record_ids", "reapproved_ids")}}


def approve(*, description, hsn, item_id=None, item_ids=None, user, source: str = A.LICENCE_DETAIL, expected_version: int | None = None,
            expected_links: dict[int, list[int]] | None = None, extend_sion=False,
            workspace_source: tuple[int, int] | None = None, reapproval_sources=None, lock_licence_rows=True,
            workspace_members: dict[int, int] | None = None, allow_multiple=False, allow_new_hsn_chapter=False, norm_override=False, confirm_reapproval=False) -> dict:
    """Create or revise the approval for (description, HSN) and apply it to every matching record. ``item_id=None`` is a
    deliberate clear. Idempotent (same item + status = UNCHANGED, no new MappingChange unless a record had drifted)."""
    key, kh, hsn = _identity(description, hsn)
    requested = item_ids if item_ids is not None else ([] if item_id is None else [item_id])
    if not isinstance(requested, list) or len(requested) > 50 or any(type(pk) is not int or pk <= 0 for pk in requested):
        raise MatchValidationError("Select up to 50 existing Item Names.")
    if item_ids is not None and item_id is not None:
        raise MatchValidationError("Supply item_ids or item_id.")
    ids = sorted(set(requested))
    if len(ids) > 1 and not allow_multiple:
        raise MatchValidationError("Select one canonical Item Name.")
    item_id = ids[0] if ids else None
    if source not in dict(A.SOURCES):
        raise MatchValidationError("Unknown source")
    if ids and ItemNameModel.objects.filter(pk__in=ids, is_active=True).count() != len(ids):
        raise MatchValidationError("Choose existing, active Item Names from Masters → Item Names.")
    if workspace_source and not ids:
        raise MatchValidationError("Select at least one existing Item Name.")
    status = A.USER_APPROVED if item_id else A.USER_APPROVED_CLEAR
    with transaction.atomic():
        lock_identities([(kh, hsn)])
        # Lock each decision before its affected licences and source records.
        legacy = A.objects.filter(key_hash=dm.key_hash(key), hsn_code=hsn, description=description).first()
        approval, created = A.objects.select_for_update(no_key=True).get_or_create(
            key_hash=legacy.key_hash if legacy else kh, hsn_code=hsn, defaults={"description_key": key, "description": description, "item_id": item_id, "status": status,
                                                 "source": source, "created_by": user, "updated_by": user})
        previous_item, previous_status = (None, "") if created else (approval.item_id, approval.status if approval.is_active else "REVOKED")
        previous_ids = [] if created else approval.approved_item_ids
        if len(previous_ids) > 1 and item_ids is None:
            raise MatchValidationError("Open Item Report to edit this multi-name approval.")
        if created and expected_version not in (None, 0):
            raise ApprovalConcurrencyError(0)
        if not created and expected_version is not None and expected_version != approval.version and not (
                workspace_source and expected_version == 0 and approval.is_active and previous_ids == ids):
            raise ApprovalConcurrencyError(approval.version, approval.pk)
        if workspace_source and not created and approval.is_active and previous_ids and previous_ids != ids:
            raise MatchValidationError("An active approval already identifies these records with different Item Names.")
        if created:
            action = V.CLEAR if not item_id else V.CREATE
        elif not approval.is_active:
            action = V.REACTIVATE
        elif previous_ids != ids or approval.status != status:
            action = V.CLEAR if not item_id else V.REVISE
        else:
            action = "UNCHANGED"
        if not created and action == "UNCHANGED" and approval.source == A.PLANNING_RULE and source != A.PLANNING_RULE:
            # A human confirming a rule-made mapping takes ownership, so a later rule change can no longer override it.
            approval.source, approval.updated_by = source, user
            approval.save(update_fields=["source", "updated_by", "updated_on"])
        if not created and action != "UNCHANGED":
            approval.version += 1
            approval.item_id, approval.status, approval.is_active, approval.source, approval.updated_by = item_id, status, True, source, user
            approval.save()
        if action != "UNCHANGED" and (len(ids) > 1 or len(previous_ids) > 1):
            approval.additional_items.set(ids[1:])
        approval = A.objects.select_related("item", "updated_by").prefetch_related("additional_items").get(pk=approval.pk)
        if lock_licence_rows:
            lock_matching_licences([(description, hsn)])
        records = records_for(description, hsn, lock=True)
        if workspace_members is not None and {r.pk: r.mapping_source_revision for r in records} != workspace_members:
            raise ApprovalConcurrencyError(approval.version, approval.pk)
        if len(records) > MAX_RECORDS:
            # Bounded locks / re-plans per decision (largest real combination today: 1,024 records on 600 licences).
            raise MatchValidationError(f"This Description + HSN matches {len(records)} records (limit {MAX_RECORDS}) — contact an administrator")
        if expected_links:  # the row(s) the user clicked: their links must still be what the user saw (checked under the lock)
            links = _current_links(r.pk for r in records)
            now = {r.pk: links.get(r.pk, []) for r in records}
            stale = [pk for pk, links in expected_links.items() if now.get(pk) != sorted(links)]
            if stale:
                raise ApprovalConcurrencyError(approval.version, approval.pk, import_item_ids=stale)
        confirm_ids = set(expected_links or ())
        if confirm_reapproval:  # a planning rule re-decides rows flagged for re-approval (their description/HSN changed)
            confirm_ids.update(r.pk for r in records if r.mapping_reapproval_required)
        if workspace_source:
            source_id, source_revision = workspace_source
            versions = {**(reapproval_sources or {}), source_id: source_revision}
            current = {r.pk: r.mapping_source_revision for r in records}
            stale = [pk for pk, revision in versions.items() if current.get(pk) != revision]
            if stale:
                raise ApprovalConcurrencyError(approval.version, approval.pk, stale)
            confirm_ids.update(versions)
        result = _apply_records(approval, records, user=user, extend_sion=extend_sion, confirm_ids=confirm_ids,
                                allow_new_hsn_chapter=workspace_source is not None or allow_new_hsn_chapter, norm_override=norm_override,
                                change_detail={"action": action, "previous_item_id": previous_item, "source": source})
        if workspace_source and source_id not in result["affected_record_ids"] and not (
                result["applied"] or result["reapproved_ids"]
                or (workspace_members is not None and result["affected_record_ids"])):
            raise MatchValidationError(next(
                (conflict["reason"] for conflict in result["conflict_details"] if conflict["import_item_id"] == source_id),
                _skipped_source_reason(source_id)))
        detail = {"source": source, "item_ids": ids, "previous_item_ids": previous_ids,
                  "description": description, "hsn_code": hsn,
                  "source_item_ids": sorted(confirm_ids), "reapproved_ids": result["reapproved_ids"],
                  "added_sions": result["added_sions"],
                  "sions": sorted({code for codes in dm._licence_sions(r.license_id for r in records).values() for code in codes})}
        version = None
        if action != "UNCHANGED":
            version = _version(approval, action=action, user=user, previous_item_id=previous_item, previous_status=previous_status, result=result,
                               detail=detail)
        if action != "UNCHANGED" or result["applied"] or result["reapproved_ids"] or result["added_sions"]:
            _audit(approval, version, result, user=user, action=action,
                   extra={"previous_item_id": previous_item, **detail})
        from apps.license.services.product_intelligence.item_name_mapping import drop_counts_cache
        transaction.on_commit(drop_counts_cache, robust=True)
    return _result(approval, action, result)


def revoke(approval_id: int, user) -> dict:
    """Deactivate the approval (history kept). Records keep their links; an active description-only mapping for the key
    is then applied to the combination's non-overridden records (versioned by ``dm._apply``)."""
    with transaction.atomic():
        approval = A.objects.select_for_update(no_key=True, of=("self",)).select_related("item").filter(pk=approval_id).first()
        if approval is None:
            raise MatchValidationError("Unknown approved mapping")
        if not approval.is_active:
            return {"approval": serialise(approval), "action": "UNCHANGED", "records": 0, "licences": 0, "applied": 0, "unchanged": 0, "overridden": 0,
                    "conflicts": 0, "conflict_details": [], "conflict_licences": [], "mapping_change": None, "reapplied": 0}
        previous_item, previous_status = approval.item_id, approval.status
        approval.version += 1
        approval.is_active, approval.updated_by = False, user
        approval.save()
        # Lock order = save_for_key: description mapping row, then the records.
        mapping = dm.ImportDescriptionMapping.objects.select_for_update(no_key=True).filter(
            key_hash=dm.key_hash(approval.description_key), is_active=True).first()
        lock_matching_licences([(approval.description, approval.hsn_code)])
        records = records_for(approval.description, approval.hsn_code, lock=True)
        over = set(ImportItemNameOverride.objects.filter(import_item_id__in=[r.pk for r in records]).values_list("import_item_id", flat=True))
        result = {"records": len(records), "licences": len({r.license_id for r in records}), "applied": 0, "unchanged": len(records) - len(over),
                  "overridden": len(over), "conflicts": 0, "unverified": 0, "mapping_change": None, "conflict_details": [], "conflict_licences": []}
        reapplied = 0
        if mapping is not None and records:
            res = dm._apply(mapping, records, user=user, status=dm.ImportItemDescriptionMapping.APPLIED,
                            change_detail={"action": "APPROVAL_REVOKE", "approval": approval.pk, "hsn_code": approval.hsn_code})
            reapplied = res["applied"]
            result.update({"applied": res["applied"], "unchanged": res["unchanged"], "conflicts": res["conflicts"], "mapping_change": res["mapping_change"],
                           "conflict_details": res["conflict_details"], "conflict_licences": res["conflict_licences"]})
        version = _version(approval, action=V.REVOKE, user=user, previous_item_id=previous_item, previous_status=previous_status, result=result,
                           detail={"description_mapping_reapplied": reapplied})
        _audit(approval, version, result, user=user, action=V.REVOKE, extra={"previous_item_id": previous_item, "reapplied": reapplied})
        from apps.license.services.product_intelligence.item_name_mapping import drop_counts_cache
        transaction.on_commit(drop_counts_cache, robust=True)
    return {"approval": serialise(approval), "action": V.REVOKE, **{k: result[k] for k in (
        "records", "licences", "applied", "unchanged", "overridden", "conflicts", "conflict_details", "conflict_licences", "mapping_change")},
            "reapplied": reapplied}


def repoint(approval_id: int, new_item_id: int, *, user, expected_item_id: int | None = None, expected_version: int | None = None,
            reason: str = "") -> dict | None:
    """Consolidation / item merge: re-point an active approval to the surviving Item Name (CONSOLIDATION version + audit,
    never silent) and apply it to the combination's records. Returns None when the approval no longer matches
    (``expected_*``) — the caller reports it, nothing is changed. Caller holds a transaction."""
    approval = A.objects.select_for_update(no_key=True, of=("self",)).select_related("item").filter(pk=approval_id, is_active=True).first()
    if approval is None or not approval.item_id or approval.item_id == new_item_id:
        return None
    if len(approval.approved_item_ids) > 1:
        return None
    if (expected_item_id is not None and approval.item_id != expected_item_id) or (expected_version is not None and approval.version != expected_version):
        return None
    previous_item, previous_status = approval.item_id, approval.status
    approval.version += 1
    approval.item_id, approval.status, approval.source, approval.updated_by = new_item_id, A.USER_APPROVED, A.CONSOLIDATION, user
    approval.save()
    approval = A.objects.select_related("item", "updated_by").get(pk=approval.pk)
    records = records_for(approval.description, approval.hsn_code, lock=True)
    result = _apply_records(approval, records, user=user, change_detail={"action": V.CONSOLIDATION, "previous_item_id": previous_item, "reason": reason})
    version = _version(approval, action=V.CONSOLIDATION, user=user, previous_item_id=previous_item, previous_status=previous_status, result=result,
                       detail={"reason": reason})
    _audit(approval, version, result, user=user, action=V.CONSOLIDATION, extra={"previous_item_id": previous_item, "reason": reason})
    return {"approval_id": approval.pk, "from_item_id": previous_item, "to_item_id": new_item_id, "version": approval.version,
            "applied": result["applied"], "conflicts": result["conflicts"]}


def active_for_item(item_id: int) -> list[ImportItemMappingApproval]:
    return list(A.objects.filter(item_id=item_id, is_active=True).order_by("pk"))


def apply_for_records(records) -> dict:
    """Automatic path (new / re-described / re-HSN'd records, licence saves): apply active approvals to the records they
    cover (``plan_impact=False`` like ``dm.auto_apply``). Returns ``{covered: {pk}, applied: n, conflicts: n}``. Caller holds
    the transaction and has locked the records."""
    from apps.license.services.norm_import_mapping import apply_inherited

    records = list(records)
    scoped = apply_inherited(records)
    records = [row for row in records if row.pk not in scoped]
    cov = coverage((r for r in records if not r.mapping_reapproval_required), include_legacy=False)
    by_approval: dict[int, list] = defaultdict(list)
    approvals = {}
    for record in records:
        if approval := cov.get(record.pk):
            by_approval[approval.pk].append(record)
            approvals[approval.pk] = approval
    applied = conflicts = 0
    for approval_id in sorted(by_approval):
        approval = approvals[approval_id]
        if len(approval.approved_item_ids) > 1 and approval.source != A.MAPPING_WORKSPACE:
            conflicts += len(by_approval[approval_id])
            continue
        result = _apply_records(approval, by_approval[approval_id], user=None,
                                plan_impact=False, change_detail={"action": "AUTO"})
        applied += result["applied"]
        conflicts += result["conflicts"]
    return {"covered": set(cov) | scoped, "applied": applied, "conflicts": conflicts}


# --- listing / history ------------------------------------------------------------------------------------------------

def listing(*, q: str = "", status: str = "", offset: int = 0, limit: int = 50) -> dict:
    offset, limit = max(0, int(offset)), max(1, min(int(limit), 100))
    base = A.objects.filter(is_active=True)
    counts = {"approved": base.filter(status=A.USER_APPROVED).count(), "cleared": base.filter(status=A.USER_APPROVED_CLEAR).count()}
    qs = A.objects.all()
    status = (status or "").upper()
    if status == "REVOKED":
        qs = qs.filter(is_active=False)
    else:
        qs = qs.filter(is_active=True)
        if status in ("APPROVED", A.USER_APPROVED):
            qs = qs.filter(status=A.USER_APPROVED)
        elif status in ("CLEARED", A.USER_APPROVED_CLEAR):
            qs = qs.filter(status=A.USER_APPROVED_CLEAR)
    if q:
        k = dm.description_key(q)
        cond = Q(item__name__icontains=q) | Q(hsn_code__startswith=q.strip())
        if k:
            cond |= Q(description_key__contains=k)
        qs = qs.filter(cond)
    qs = qs.select_related("item", "updated_by").prefetch_related("additional_items").order_by("-updated_on", "-pk")
    total = qs.count()
    page = list(qs[offset:offset + limit])
    stats = stats_for(page)
    return {"rows": [serialise(a, stats[a.pk]) for a in page], "total": total, "counts": counts, "offset": offset, "limit": limit}


def history(approval_id: int) -> list[dict]:
    approval = A.objects.filter(pk=approval_id).first()
    if approval is None:
        raise MatchValidationError("Unknown approved mapping")
    versions = list(V.objects.filter(approval=approval).select_related("user").order_by("-version", "-pk"))
    ids = {i for v in versions for i in (v.item_id, v.previous_item_id) if i}
    names = dict(ItemNameModel.objects.filter(pk__in=ids).values_list("pk", "name")) if ids else {}
    return [{"id": v.pk, "version": v.version, "action": v.action, "status": v.status, "previous_status": v.previous_status,
             "item": {"id": v.item_id, "name": names.get(v.item_id, "")} if v.item_id else None,
             "previous_item": {"id": v.previous_item_id, "name": names.get(v.previous_item_id, "")} if v.previous_item_id else None,
             "records": v.records, "licences": v.licences, "mapping_change": v.mapping_change_id, "user": getattr(v.user, "username", None),
             "time": v.created_on.isoformat(), "detail": v.detail} for v in versions]


def repoint_for_merge(duplicate_ids, survivor_id: int, *, user=None, reason: str = "") -> list[dict]:
    """Item Name merge (management commands): every approval pointing at a merged-away Item Name moves to the survivor with a
    CONSOLIDATION version + audit (an ``ImportItemMappingApproval.item`` is PROTECT, so a merge can never skip this). Active
    approvals are also applied to their records; revoked ones only change their reference."""
    if A.objects.filter(
        Q(additional_items__in=duplicate_ids) | Q(item_id__in=duplicate_ids, additional_items__isnull=False),
    ).exists():
        raise MatchValidationError("Edit affected multi-name approvals in Item Report before merging Item Names.")
    out = []
    for a in A.objects.select_for_update(no_key=True).filter(item_id__in=list(duplicate_ids)).exclude(item_id=survivor_id).order_by("pk"):
        if a.is_active:
            res = repoint(a.pk, survivor_id, user=user, reason=reason or "item merge")
            if res:
                out.append(res)
            continue
        previous_item, previous_status = a.item_id, "REVOKED"
        a.version += 1
        a.item_id = survivor_id
        a.save()
        empty = {"records": 0, "licences": 0, "applied": 0, "unchanged": 0, "overridden": 0, "conflicts": 0, "unverified": 0, "mapping_change": None}
        version = _version(a, action=V.CONSOLIDATION, user=user, previous_item_id=previous_item, previous_status=previous_status, result=empty,
                           detail={"reason": reason or "item merge", "revoked_approval": True})
        _audit(a, version, empty, user=user, action=V.CONSOLIDATION, extra={"previous_item_id": previous_item, "reason": reason or "item merge"})
        out.append({"approval_id": a.pk, "from_item_id": previous_item, "to_item_id": survivor_id, "version": a.version, "applied": 0, "conflicts": 0})
    return out
