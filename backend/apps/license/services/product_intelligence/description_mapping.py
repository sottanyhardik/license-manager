"""Saved licence import description → Item Name(s) mappings (owner spec 2026-11-19, "automatic licence item name mapping").

The user maps each unique import description ONCE (one or several existing Item Names). The mapping is:

* keyed by a deterministic, *strict* normalisation of the original description (``description_key``) — whitespace,
  case and punctuation spacing only; no word is ever dropped, no fuzzy / semantic merge;
* applied with REPLACE semantics (``LicenseImportItemsModel.items.set``) to every existing import item with exactly that
  key, and automatically to future ones (``auto_apply`` from the import-item post_save hook);
* checked per record against its licence's SION (every selected Item Name must be legitimate for it) and HSN (the
  record's HSN chapter must be one the selected Item Names already use, when known) — a conflicting record is flagged
  ``CONFLICT`` and left unchanged, never silently assigned;
* versioned (``ImportDescriptionMappingVersion``, previous → new ids) and propagated through the existing mapping-change
  pipeline (``record_change`` archives the affected plans; each licence re-plans once).

Classification only: descriptions, quantities, CIF, debits and balances are never written. Several Item Names on one
record do not multiply its quantity or CIF (they stay at source-record level).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict

from django.db import transaction

from apps.core.models import ItemNameModel
from apps.license.models import (
    ImportDescriptionMapping, ImportDescriptionMappingVersion, ImportItemDescriptionMapping, ImportItemMappingApproval, ImportItemNameOverride, LicenseImportItemsModel,
    MappingChange, ProductIntelAuditEvent,
)
from apps.license.services.product_matching import MatchValidationError

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_QUOTES = {ord("‘"): "'", ord("’"): "'", ord("“"): '"', ord("”"): '"'}
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍﻿"), None)
MAX_ITEMS = 20
MAX_DESCRIPTION = 2000  # LicenseImportItemsModel.description max_length


def description_key(text: str | None) -> str:
    """Deterministic identity of a description. Safe changes only: Unicode compatibility form, invisible characters,
    case, dash / quote variants, repeated whitespace, the space before "," ";" ")" "]" and after "(" "[", one space
    after a word-separating comma / semicolon, trailing full stop / comma. Every word and every "." ":" "/" stays where
    it is (so "0 .5" ≠ "0.5"; "1,000" is kept), and CRUDE / REFINED / RBD / PKO / OLIVE … always distinguish descriptions."""
    s = unicodedata.normalize("NFKC", text or "").translate(_INVISIBLE).translate(_DASHES).translate(_QUOTES).upper()
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,;)\]])", r"\1", s)                  # "OIL ," → "OIL,"
    s = re.sub(r"([(\[])\s+", r"\1", s)                    # "( CRUDE" → "(CRUDE"
    s = re.sub(r"(?<!\d)([,;])(?=[^\s\d])", r"\1 ", s)     # "OIL,PKO" → "OIL, PKO"; "1,000" untouched
    return s.rstrip(" .,")


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


# --- context checks -----------------------------------------------------------------------------------------------

def _licence_sions(license_ids) -> dict[int, set[str]]:
    from apps.license.models import LicenseExportItemModel

    out: dict[int, set[str]] = defaultdict(set)
    for lic, code in (LicenseExportItemModel.objects.filter(license_id__in=set(license_ids), norm_class__isnull=False)
                      .values_list("license_id", "norm_class__norm_class").distinct()):
        out[lic].add(code)
    return out


def _legit_sions(items) -> dict[int, set[str] | None]:
    """Item Name id → SION codes it is legitimate for (``norms``, else the FK); None = unrestricted (no norm data)."""
    out = {}
    for item in items:
        codes = {n.norm_class for n in item.norms.all()} or ({item.sion_norm_class.norm_class} if item.sion_norm_class_id else set())
        out[item.pk] = codes or None
    return out


def _chapters(item_ids, exclude_import_ids) -> dict[int, set[str]]:
    """Item Name id → HSN chapters of the import items it is linked to, EXCLUDING the records being mapped now (their
    current links must not vouch for themselves)."""
    out: dict[int, set[str]] = defaultdict(set)
    through = LicenseImportItemsModel.items.through
    for name_id, hsn in (through.objects.filter(itemnamemodel_id__in=list(item_ids)).exclude(licenseimportitemsmodel_id__in=list(exclude_import_ids))
                         .values_list("itemnamemodel_id", "licenseimportitemsmodel__hs_code__hs_code")):
        if hsn:
            out[name_id].add(str(hsn)[:2])
    return out


def _conflict(record, items, legit, chapters, sions, *, check_sion=True, check_hsn_chapter=True) -> tuple[str, str]:
    """→ (conflict, note). A conflict blocks the record (left unchanged, flagged): an Item Name not legitimate for the
    licence's SION, or one whose known HSN chapters exclude the record's chapter (every Item Name is checked). A note
    is informational — the context could not be verified (no HSN / no SION / no reference data) — and is shown."""
    licence_sions = sions.get(record.license_id, set())
    notes = []
    if licence_sions:
        wrong = [i.name for i in items if check_sion and legit[i.pk] is not None and not (legit[i.pk] & licence_sions)]
        if wrong:
            return f"{', '.join(wrong)} not legitimate for licence SION {', '.join(sorted(licence_sions))}", ""
        unrestricted = [i.name for i in items if legit[i.pk] is None]
        if unrestricted:
            notes.append(f"no SION data for {', '.join(unrestricted)}")
    else:
        notes.append("licence has no SION")
    hsn = (record.hs_code.hs_code if record.hs_code_id else "") or ""
    if not hsn:
        notes.append("record has no HSN")
    else:
        wrong = [f"{i.name} ({', '.join(sorted(chapters[i.pk]))})" for i in items if check_hsn_chapter and chapters.get(i.pk) and hsn[:2] not in chapters[i.pk]]
        if wrong:
            return f"HSN {hsn} is outside the chapters used by {', '.join(wrong)}", ""
        unknown = [i.name for i in items if not chapters.get(i.pk)]
        if unknown:
            notes.append(f"no HSN history for {', '.join(unknown)}")
    return "", ("Not verified: " + "; ".join(notes)) if notes else ""


def _records_for(key: str, *, lock: bool = False, raw_descriptions=None) -> list:
    """Every import item whose description has exactly this key. ``raw_descriptions``: the original wordings with this key
    when the caller already knows them (bulk) — they are re-checked against the key, never trusted blindly."""
    if raw_descriptions is None:
        raw_descriptions = (LicenseImportItemsModel.objects.exclude(description__isnull=True).exclude(description="")
                            .values_list("description", flat=True).distinct())
    raw_hits = [d for d in raw_descriptions if description_key(d) == key]
    qs = LicenseImportItemsModel.objects.filter(description__in=raw_hits)
    if lock:
        from apps.license.services.product_intelligence.import_item_approval import lock_licences

        lock_licences(list(qs.order_by().values_list("license_id", flat=True).distinct()))
        qs = qs.select_for_update(no_key=True, of=("self",))
    return list(qs.select_related("hs_code", "license").prefetch_related("items").order_by("pk"))


# --- apply ----------------------------------------------------------------------------------------------------------

def _apply(mapping: ImportDescriptionMapping, records: list, *, user, status: str, change_detail: dict, plan_impact: bool = True,
           chapters: dict | None = None) -> dict:
    """REPLACE the records' Item Names with the mapping's set (conflicts flagged). Caller holds the transaction.
    ``chapters``: HSN reference computed once by a bulk run before any of its writes (order-independent results)."""
    from apps.license.services.product_intelligence.propagation import record_change
    from apps.license.services.replan_requests import mark_license_replan_source_changed

    # Row overrides (Licence Detail -> Import Items, owner decision 2026-11-20) are never re-applied or reverted.
    overridden_ids = set(ImportItemNameOverride.objects.filter(import_item_id__in=[r.pk for r in records]).values_list("import_item_id", flat=True))
    overridden = len(overridden_ids)
    if overridden_ids:
        records = [r for r in records if r.pk not in overridden_ids]
    # An active Description + HSN approval outranks this description-only mapping (owner amendment 2026-11-20).
    from apps.license.services.product_intelligence import import_item_approval as ia

    from apps.license.services.norm_import_mapping import configured_source_ids

    approved_ids = set(ia.coverage(records)) | configured_source_ids(records) | {r.pk for r in records if r.mapping_reapproval_required}
    approved = len(approved_ids)
    if approved_ids:
        records = [r for r in records if r.pk not in approved_ids]
    items = list(mapping.items.prefetch_related("norms").select_related("sion_norm_class").order_by("pk"))
    item_ids = [i.pk for i in items]
    legit = _legit_sions(items)
    chapters = _chapters(item_ids, [r.pk for r in records]) if chapters is None else chapters
    sions = _licence_sions(r.license_id for r in records)
    existing = {a.import_item_id: a for a in ImportItemDescriptionMapping.objects.filter(import_item_id__in=[r.pk for r in records])}
    to_link, conflicts, unchanged, note_only = [], [], 0, []
    notes: dict[int, str] = {}
    for r in records:
        reason, notes[r.pk] = _conflict(r, items, legit, chapters, sions)
        current = sorted(i.pk for i in r.items.all())
        app = existing.get(r.pk)
        if reason:
            conflicts.append((r, reason, current))
        elif current == item_ids and app and app.mapping_id == mapping.pk and app.applied_version == mapping.version and app.status != app.CONFLICT:
            unchanged += 1  # idempotent / retry-safe
            if (app.detail or "") != notes[r.pk]:
                note_only.append((r, app))  # verification note changed (e.g. HSN data appeared) — refresh it, links untouched
        else:
            to_link.append((r, current))
    change = None
    if to_link:
        # One mapping version per call, recorded BEFORE any link is written (the archive holds the superseded plans).
        change = record_change(kind=MappingChange.DESCRIPTION_MAPPING, user=user, source_model="license.ImportDescriptionMapping",
                               source_refs=[mapping.pk], import_item_ids=[r.pk for r, _ in to_link],
                               detail={**change_detail, "mapping": mapping.pk, "version": mapping.version, "item_ids": item_ids},
                               plan_impact=plan_impact)
    rows = []
    for r, current in to_link:
        if current != item_ids:
            r.items.set(item_ids)  # REPLACE
        app = existing.get(r.pk)
        rows.append(ImportItemDescriptionMapping(import_item=r, mapping=mapping, applied_version=mapping.version, status=status,
                                                 detail=notes.get(r.pk, "")[:1000], previous_item_ids=app.previous_item_ids if app else current))
    for r, reason, current in conflicts:
        app = existing.get(r.pk)
        rows.append(ImportItemDescriptionMapping(import_item=r, mapping=mapping, applied_version=mapping.version, status=ImportItemDescriptionMapping.CONFLICT,
                                                 detail=reason[:1000], previous_item_ids=app.previous_item_ids if app else current))
    for r, app in note_only:
        rows.append(ImportItemDescriptionMapping(import_item=r, mapping=mapping, applied_version=mapping.version, status=app.status,
                                                 detail=notes[r.pk][:1000], previous_item_ids=app.previous_item_ids))
    if rows:  # one upsert instead of a SELECT + write per record (no signals listen on this table)
        ImportItemDescriptionMapping.objects.bulk_create(rows, update_conflicts=True, unique_fields=["import_item"],
                                                         update_fields=["mapping", "applied_version", "status", "detail", "previous_item_ids", "applied_on"])
    for license_id in sorted({r.license_id for r, _ in to_link}):
        mark_license_replan_source_changed(license_id=license_id, reason="item_master_link_changed", source_model="license.MappingChange",
                                           source_pk=change.pk if change else None)
    conflict_licences = sorted({(r.license_id, r.license.license_number) for r, _, _ in conflicts}, key=lambda x: (x[1] or "", x[0]))
    return {"applied": len(to_link), "unchanged": unchanged, "conflicts": len(conflicts), "overridden": overridden, "approved": approved, "mapping_change": change.pk if change else None,
            "conflict_details": [{"import_item_id": r.pk, "license_id": r.license_id, "license_number": r.license.license_number, "reason": reason}
                                 for r, reason, _ in conflicts[:50]],
            "conflict_licences": [{"id": lic, "license_number": number} for lic, number in conflict_licences]}  # every one, uncapped


def validate_item_ids(item_ids) -> list[int]:
    """1..MAX_ITEMS existing, active Item Name ids (sorted, de-duplicated) or MatchValidationError."""
    if (not isinstance(item_ids, list) or not item_ids or len(item_ids) > MAX_ITEMS
            or not all(isinstance(i, int) and not isinstance(i, bool) and i > 0 for i in item_ids)):
        raise MatchValidationError(f"Select between 1 and {MAX_ITEMS} existing Item Names")
    wanted = sorted(set(item_ids))
    if set(ItemNameModel.objects.filter(pk__in=wanted, is_active=True).values_list("pk", flat=True)) != set(wanted):
        raise MatchValidationError("Choose existing, active Item Names (create a missing one in Masters → Item Names first)")
    return wanted


def save_mapping(*, description: str, item_ids: list[int], user, expected_version: int | None = None, require_version: bool = False) -> dict:
    """Create or REPLACE the mapping for this description and apply it to every existing record with the same key.
    All-or-nothing; idempotent (same set → nothing rewritten); ``expected_version`` guards concurrent edits
    (``require_version``: an existing mapping can only be edited with the version the user saw)."""
    if len(description or "") > MAX_DESCRIPTION:
        raise MatchValidationError(f"Descriptions are at most {MAX_DESCRIPTION} characters")
    key = description_key(description)
    if not key:
        raise MatchValidationError("A description is required")
    return save_for_key(key=key, description=description, item_ids=item_ids, user=user, expected_version=expected_version,
                        require_version=require_version)


def save_for_key(*, key: str, description: str, item_ids: list[int], user, expected_version: int | None = None, require_version: bool = False,
                 raw_descriptions=None, source: str = "row", batch: str = "", validated: bool = False, chapters: dict | None = None) -> dict:
    """``save_mapping`` for an already computed strict key (one description = one mapping; bulk calls this per key with
    ids it has already validated)."""
    wanted = sorted(set(item_ids)) if validated else validate_item_ids(item_ids)
    with transaction.atomic():
        mapping, created = ImportDescriptionMapping.objects.select_for_update(no_key=True).get_or_create(
            key_hash=key_hash(key), defaults={"description_key": key, "description": description.strip()[:5000], "created_by": user, "updated_by": user})
        previous = [] if created else sorted(mapping.items.values_list("pk", flat=True))
        if not created and require_version and expected_version is None:
            raise MatchValidationError("This description already has a mapping — reload it and edit that version")
        if not created and expected_version is not None and expected_version != mapping.version:
            raise MatchValidationError(f"This mapping was changed by someone else (now version {mapping.version}) — reload and try again")
        if created or previous != wanted or not mapping.is_active:
            if not created:
                mapping.version += 1
            mapping.is_active, mapping.updated_by = True, user
            mapping.save()
            mapping.items.set(wanted)
            action = ImportDescriptionMappingVersion.CREATE if created else ImportDescriptionMappingVersion.REPLACE
            version = ImportDescriptionMappingVersion.objects.create(mapping=mapping, version=mapping.version, action=action,
                                                                     item_ids=wanted, previous_item_ids=previous, user=user)
        else:
            action, version = "UNCHANGED", None
        records = _records_for(key, lock=True, raw_descriptions=raw_descriptions)
        result = _apply(mapping, records, user=user, status=ImportItemDescriptionMapping.APPLIED, chapters=chapters,
                        change_detail={"action": action, "previous_item_ids": previous, "source": source, **({"batch": batch} if batch else {})})
        if version is not None and result["mapping_change"]:
            version.mapping_change_id = result["mapping_change"]
            version.save(update_fields=["mapping_change"])
        ProductIntelAuditEvent.objects.create(action="import_description_mapped", user=user, detail={
            "mapping": mapping.pk, "version": mapping.version, "key": key[:300], "action": action, "item_ids": wanted,
            "previous_item_ids": previous, "applied": result["applied"], "conflicts": result["conflicts"], "source": source,
            **({"batch": batch} if batch else {})})
    return {"mapping": serialise(mapping), "action": action, **result}


def reapply(mapping_id: int, *, user) -> dict:
    """Retry-safe: re-apply the current version to every record with its key (records already current are skipped)."""
    with transaction.atomic():
        mapping = ImportDescriptionMapping.objects.select_for_update(no_key=True).filter(pk=mapping_id, is_active=True).first()
        if mapping is None:
            raise MatchValidationError("Unknown mapping")
        result = _apply(mapping, _records_for(mapping.description_key, lock=True), user=user,
                        status=ImportItemDescriptionMapping.APPLIED, change_detail={"action": "REAPPLY"})
        ProductIntelAuditEvent.objects.create(action="import_description_reapplied", user=user, detail={
            "mapping": mapping.pk, "version": mapping.version, "applied": result["applied"], "conflicts": result["conflicts"]})
    return {"mapping": serialise(mapping), **result}


def auto_apply(import_item_id: int) -> str | None:
    """Future records: an exact-key saved mapping is applied automatically (status AUTO). Returns the status, or None
    when there is no mapping (the description then shows as Mapping Required). Idempotent."""
    with transaction.atomic():
        from apps.license.services.product_intelligence import import_item_approval as ia

        probe = LicenseImportItemsModel.objects.filter(pk=import_item_id).only("description", "license_id").first()
        probe_key = description_key(probe.description) if probe else None
        if not probe_key:
            return None
        ia.lock_approvals(ia.identity_hashes(probe.description))
        mapping = (ImportDescriptionMapping.objects.select_for_update(no_key=True)
                   .filter(key_hash=key_hash(probe_key), is_active=True).first())
        ia.lock_licences([probe.license_id])
        record = (LicenseImportItemsModel.objects.select_for_update(of=("self",)).filter(pk=import_item_id)
                  .select_related("hs_code", "license").prefetch_related("items").first())
        if record is None or not (record.description or "").strip():
            return None
        if record.mapping_reapproval_required:
            return None
        if ia.apply_for_records([record])["covered"]:
            return "APPROVED"  # Description + HSN approval (or clear) decides; the description mapping never applies
        if ImportItemNameOverride.objects.filter(import_item_id=record.pk).exists():
            return None
        if mapping is None or description_key(record.description) != probe_key:
            return None
        # A new / re-described record: versioned and its licence re-planned, without a per-record plan archive (bulk imports).
        result = _apply(mapping, [record], user=None, status=ImportItemDescriptionMapping.AUTO,
                        change_detail={"action": "AUTO", "import_item": record.pk}, plan_impact=False)
    if result["overridden"]:
        return None  # row override: the saved mapping does not apply to this record
    return ImportItemDescriptionMapping.CONFLICT if result["conflicts"] else ImportItemDescriptionMapping.AUTO


def schedule_bulk_mapping(ids, *, using):
    """Bulk inserts omit post_save; apply the same registry after commit."""
    def apply():
        from apps.license.services.product_intelligence import import_item_approval as ia

        with transaction.atomic(using=using):
            sources = LicenseImportItemsModel.objects.filter(pk__in=ids).order_by()
            ia.lock_approvals({
                key for description in sources.values_list("description", flat=True).distinct()
                for key in ia.identity_hashes(description)
            })
            ia.lock_licences(list(sources.values_list("license_id", flat=True).distinct()))
            records = list(sources.select_for_update(no_key=True, of=("self",)).select_related("hs_code").order_by("pk"))
            ia.apply_for_records(records)

    transaction.on_commit(apply, using=using, robust=True)


def apply_for_licence(license_id: int) -> int:
    """Bulk saves (incl. ``bulk_create``, which sends no post_save): apply every exact saved description mapping to this
    licence's import items that do not carry its current version yet. Returns the number of records mapped (AUTO)."""
    mapped = 0
    with transaction.atomic():
        from apps.license.services.product_intelligence import import_item_approval as ia

        descriptions = list(LicenseImportItemsModel.objects.filter(license_id=license_id).order_by()
                            .values_list("description", flat=True).distinct())
        ia.lock_approvals({key for description in descriptions for key in ia.identity_hashes(description)})
        hashes = {key_hash(key) for description in descriptions if (key := description_key(description))}
        mappings = list(ImportDescriptionMapping.objects.select_for_update(no_key=True)
                        .filter(key_hash__in=hashes, is_active=True).order_by("pk"))
        ia.lock_licences([license_id])
        records = list(LicenseImportItemsModel.objects.select_for_update(of=("self",)).filter(license_id=license_id)
                       .exclude(description__isnull=True).exclude(description="").select_related("hs_code", "license").prefetch_related("items").order_by("pk"))
        ia.apply_for_records(records)  # approvals first; their records are skipped by ``_apply`` below
        by_hash: dict[str, list] = defaultdict(list)
        for r in records:
            k = description_key(r.description)
            if k:
                by_hash[key_hash(k)].append(r)
        for mapping in mappings:
            if mapping.key_hash not in by_hash:
                continue
            result = _apply(mapping, by_hash[mapping.key_hash], user=None, status=ImportItemDescriptionMapping.AUTO,
                            change_detail={"action": "AUTO", "license": license_id}, plan_impact=False)
            mapped += result["applied"]
    return mapped


def serialise(m: ImportDescriptionMapping) -> dict:
    return {"id": m.pk, "version": m.version, "description": m.description, "key": m.description_key,
            "items": [{"item_id": i.pk, "name": i.name} for i in m.items.order_by("name")]}


# --- listing --------------------------------------------------------------------------------------------------------

MAPPING_REQUIRED, APPLIED, AUTO, CONFLICT, PARTIAL = "MAPPING_REQUIRED", "APPLIED", "AUTO", "CONFLICT", "PARTIAL"
USER_APPROVED = "USER_APPROVED"  # every (description, HSN) combination present is covered by an active approval


HSN_WS = " \t\n\r\u00a0"  # the ONE HSN trim set (space, tab, LF, CR, NBSP) — Python (``norm_hsn``) and SQL (BTRIM) must agree


def norm_hsn(value) -> str:
    """Canonical HSN identity: trimmed of exactly ``HSN_WS`` ("" = no HSN). The SQL side uses ``BTRIM(col, HSN_WS)``."""
    return ("" if value is None else str(value)).strip(HSN_WS)


def description_index() -> dict[str, dict]:
    """strict key → {description, wordings (raw), record_ids, licences, numbers, hsn, sion, values} over every described
    licence import item. ``values`` is what filter conditions evaluate (description wordings, HSN codes, SION norms)."""
    rows = list(LicenseImportItemsModel.objects.exclude(description__isnull=True).exclude(description="")
                .values_list("pk", "description", "hs_code__hs_code", "license_id", "license__license_number"))
    sions = _licence_sions({r[3] for r in rows})
    keys: dict[str, str] = {}
    groups: dict[str, dict] = {}
    for pk, desc, hsn, lic, number in rows:
        if desc not in keys:
            keys[desc] = description_key(desc)
        k = keys[desc]
        if not k:
            continue
        g = groups.setdefault(k, {"key": k, "counts": defaultdict(int), "record_ids": [], "hsn": set(), "sion": set(), "licences": set(),
                                  "numbers": set(), "refs": {}, "combos": defaultdict(list), "exact_combos": defaultdict(list)})
        g["counts"][desc] += 1
        g["record_ids"].append(pk)
        g["combos"][norm_hsn(hsn)].append(pk)
        g["exact_combos"][desc, norm_hsn(hsn)].append(pk)
        g["licences"].add(lic)
        g["numbers"].add(number)
        g["refs"][lic] = number  # distinct licences: id → licence number (a licence with two matching records appears once)
        if hsn:
            g["hsn"].add(hsn)
        g["sion"] |= sions.get(lic, set())
    for g in groups.values():
        g["wordings"] = sorted(g["counts"])
        g["description"] = max(g["counts"].items(), key=lambda kv: (kv[1], kv[0]))[0]
        g["values"] = {"description": g["wordings"], "hsn": sorted(g["hsn"]), "sion": sorted(g["sion"])}
    return groups


def licence_refs(group: dict) -> list[dict]:
    """Every distinct licence holding a record with this description: ``[{id, license_number}]`` by licence number."""
    return [{"id": lic, "license_number": number} for lic, number in sorted(group["refs"].items(), key=lambda kv: (kv[1] or "", kv[0]))]


def descriptions(*, q: str = "", status: str = "", sion: str = "", offset: int = 0, limit: int = 50, filters=None) -> dict:
    offset, limit = max(0, int(offset)), max(1, min(int(limit), 100))
    out, summary, index = description_rows(q=q, status=status, sion=sion, filters=filters)
    page = out[offset:offset + limit]
    for r in page:  # every distinct licence, built for the returned page only
        r["licences"] = licence_refs(index[r["key"]])
    return {"rows": page, "total": len(out), "total_records": sum(r["records"] for r in out),
            "summary": summary, "offset": offset, "limit": limit}


def description_rows(*, q: str = "", status: str = "", sion: str = "", filters=None, index: dict | None = None) -> tuple[list[dict], dict, dict]:
    """One row per unique description key across all licence import items, with its saved mapping and status:
    MAPPING_REQUIRED (no mapping) · APPLIED (current version on every record, at least one saved by a user) · AUTO (every
    record mapped automatically) · CONFLICT (some records flagged) · PARTIAL (some records not at the current version /
    links changed — retry). ``filters`` (validated with ``description_filters.clean_filters``) select rows only."""
    from apps.license.services.product_intelligence.description_filters import matches

    groups = description_index() if index is None else index
    mappings = {m.key_hash: m for m in ImportDescriptionMapping.objects.filter(is_active=True).prefetch_related("items")}
    applied_by_item: dict[int, dict] = {a["import_item_id"]: a for a in ImportItemDescriptionMapping.objects.values(
        "import_item_id", "mapping_id", "applied_version", "status", "detail")}
    overridden_ids = set(ImportItemNameOverride.objects.values_list("import_item_id", flat=True))
    approvals = {(a.description, a.hsn_code): a for a in ImportItemMappingApproval.objects.filter(is_active=True)}
    links: dict[int, set[int]] = defaultdict(set)  # actual links of records that carry a mapping (manual drift → PARTIAL)
    through = LicenseImportItemsModel.items.through
    for item_id, name_id in through.objects.filter(licenseimportitemsmodel_id__in=list(applied_by_item)).values_list("licenseimportitemsmodel_id", "itemnamemodel_id"):
        links[item_id].add(name_id)
    q_key = description_key(q) if q else ""
    out = []
    for k, g in groups.items():
        if q_key and q_key not in k:
            continue
        if sion and sion not in g["sion"]:
            continue
        if filters and not matches(g["values"], filters):
            continue
        kh = key_hash(k)
        m = mappings.get(kh)
        counts = {"applied": 0, "auto": 0, "conflict": 0, "stale": 0, "unverified": 0}
        reasons = []
        covered_ids = set()
        approved_c = cleared_c = 0
        for identity, pks in g["exact_combos"].items():
            ap = approvals.get(identity)
            if ap:
                covered_ids.update(pks)
                if ap.item_id:
                    approved_c += 1
                else:
                    cleared_c += 1
        all_covered = bool(g["exact_combos"]) and approved_c + cleared_c == len(g["exact_combos"])
        if m and not all_covered:
            wanted = {i.pk for i in m.items.all()}
            for rid in g["record_ids"]:
                if rid in overridden_ids or rid in covered_ids:
                    continue  # row override: not governed by the mapping (never stale / conflicting)
                a = applied_by_item.get(rid)
                if not a or a["mapping_id"] != m.pk or a["applied_version"] != m.version:
                    counts["stale"] += 1
                elif a["status"] != ImportItemDescriptionMapping.CONFLICT and links.get(rid, set()) != wanted:
                    counts["stale"] += 1  # links changed since (manual edit / another writer) — Retry re-applies
                elif a["status"] == ImportItemDescriptionMapping.CONFLICT:
                    counts["conflict"] += 1
                    reasons.append(a["detail"])
                else:
                    counts["auto" if a["status"] == ImportItemDescriptionMapping.AUTO else "applied"] += 1
                    if a["detail"]:
                        counts["unverified"] += 1
        row_status = (USER_APPROVED if all_covered else MAPPING_REQUIRED if m is None else CONFLICT if counts["conflict"] else PARTIAL if counts["stale"]
                      else AUTO if counts["auto"] and not counts["applied"] else APPLIED)
        out.append({
            "key": k, "description": g["description"], "wordings": len(g["wordings"]),
            "records": len(g["record_ids"]), "licence_count": len(g["licences"]), "licence_numbers": sorted(g["numbers"])[:5],
            "hsn_codes": sorted(g["hsn"]), "sion": sorted(g["sion"]), "status": row_status, "counts": counts,
            "conflicts": list(dict.fromkeys(reasons))[:3],
            "overridden": sum(1 for rid in g["record_ids"] if rid in overridden_ids),
            "combinations": len(g["exact_combos"]), "approved_combinations": approved_c, "cleared_combinations": cleared_c,
            "mapping": {"id": m.pk, "version": m.version, "items": [{"item_id": i.pk, "name": i.name} for i in sorted(m.items.all(), key=lambda x: x.name)]} if m else None,
        })
    summary = defaultdict(int)
    for r in out:
        summary[r["status"]] += 1
    if status:
        out = [r for r in out if r["status"] == status]
    order = {MAPPING_REQUIRED: 0, CONFLICT: 1, PARTIAL: 2, AUTO: 3, APPLIED: 4, USER_APPROVED: 5}
    out.sort(key=lambda r: (order[r["status"]], -r["records"], r["key"]))
    return out, dict(summary), groups
