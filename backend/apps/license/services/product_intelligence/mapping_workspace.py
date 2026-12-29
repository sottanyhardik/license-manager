"""Pending identity groups for the centralized Item Name workspace."""
from collections import Counter, defaultdict
from typing import NamedTuple

from django.core.cache import cache
from django.db.models import Q

from apps.core.models import ItemNameModel
from apps.license.models import ImportItemNameOverride, LicenseImportItemsModel
from apps.license.services.product_intelligence import description_mapping as dm, import_item_approval as ia
from apps.license.services.product_matching import normalise, text_score, tokens


PENDING_COUNT_KEY = "license:mapping-workspace:pending-count"


class Source(NamedTuple):
    id: int
    licence_id: int
    licence_number: str | None
    reapproval: bool
    revision: int
    legacy_version_id: int | None
    confirmed_norm_parent_id: int | None


def _groups():
    groups = {}
    sources = (
        LicenseImportItemsModel.objects.filter(
            Q(mapping_reapproval_required=True) | (Q(description__isnull=False) & ~Q(description="")),
        ).order_by("pk").values_list(
            "description", "hs_code__hs_code", "pk", "license_id", "license__license_number",
            "mapping_reapproval_required", "mapping_source_revision", "legacy_mapping_version_id", "confirmed_norm_parent_id",
        )
    )
    for description, hsn, *values in sources.iterator(chunk_size=3000):
        source = Source(*values)
        identity = (description or "", dm.norm_hsn(hsn))
        if identity not in groups:
            if not source.reapproval and not dm.description_key(description):
                continue
            groups[identity] = []
        groups[identity].append(source)
    decisions = ia.decisions_for(groups, active_only=False)
    inactive = [identity for identity, decision in decisions.items() if not decision.is_active]
    active_fallback = ia.decisions_for(inactive) if inactive else {}
    legacy = ia.legacy_decisions(source.legacy_version_id for records in groups.values() for source in records)
    matches, licence_ids = {}, {}
    for identity, records in groups.items():
        exact = active_fallback.get(identity, decisions.get(identity))
        for source in records:
            licence_ids[source.id] = source.licence_id
            if source.reapproval:
                continue
            historic = legacy.get(source.legacy_version_id)
            approval = exact if exact and exact.is_active else historic
            if historic and historic.item_id:
                approval = historic
            if approval and approval.status == ia.A.USER_APPROVED and approval.hsn_code == identity[1]:
                matches[source.id] = approval
    valid = ia.valid_links(matches, licence_ids=licence_ids)
    from apps.license.services.item_pivot_mapping_identity import load_source_identities

    scoped_ids = [source.id for records in groups.values() for source in records
                  if source.confirmed_norm_parent_id and not source.reapproval]
    scoped = list(LicenseImportItemsModel.objects.filter(pk__in=scoped_ids).select_related("hs_code"))
    confirmed = {pk for pk, identity in load_source_identities(scoped).sources.items() if identity.unique} if scoped else set()
    pending = {}
    for identity, records in groups.items():
        waiting = [source for source in records if source.id not in valid and source.id not in confirmed]
        if waiting:
            pending[identity] = waiting
    return groups, decisions, pending


def pending_occurrences():
    return {identity: len(records) for identity, records in _groups()[2].items()}


def _similar(page, groups):
    """Shortlist candidates by token overlap before running the existing fuzzy scorer."""
    indexed = defaultdict(list)
    names = {}
    for identity in groups:
        normalized = normalise(identity[0])
        names[identity] = normalized
        for word in tokens(normalized):
            indexed[word].append(identity)

    result = {}
    for identity in page:
        search_tokens = sorted(tokens(names[identity]), key=lambda word: (len(indexed[word]), word))
        shortlist = Counter(candidate for word in search_tokens[:6] for candidate in indexed[word])
        matches = []
        for candidate, _ in shortlist.most_common(120):
            if candidate == identity:
                continue
            score = 100 if names[identity] == names[candidate] else text_score(identity[0], candidate[0])[0]
            if score >= 76:
                matches.append((score, candidate))
        result[identity] = sorted(matches, key=lambda pair: (-pair[0], pair[1]))[:6]
    return result


def workspace_rows(*, q="", hsn="", sion="", offset=0, limit=50, count_only=False, active_only=False):
    offset, limit = max(0, offset), max(1, min(limit, 200))
    if count_only and not active_only and (cached := cache.get(PENDING_COUNT_KEY)) is not None:
        return cached  # shortcut: the full-table scan below is ~4 s per 28k import items, upgrade to an SQL aggregate
    groups, decisions, pending = _groups()
    if active_only:  # only records on licences that have not expired (same definition as Plan Active)
        from django.utils import timezone
        from apps.license.models import LicenseDetailsModel
        live = set(LicenseDetailsModel.objects.filter(license_expiry_date__gte=timezone.localdate()).values_list("pk", flat=True))
        pending = {identity: kept for identity, records in pending.items()
                   if (kept := [m for m in records if m.licence_id in live])}
    if count_only:
        if not active_only:  # same 60 s cache + commit-time invalidation as the other mapping counts
            cache.set(PENDING_COUNT_KEY, len(pending), 60)
        return len(pending)
    if sion:
        by_licence = dm._licence_sions(member.licence_id for records in pending.values() for member in records)
        pending = {identity: records for identity, records in pending.items()
                   if any(sion in by_licence.get(member.licence_id, ()) for member in records)}
    query = dm.description_key(q)
    licence_query = q.casefold()
    keys = sorted(
        identity for identity, records in pending.items()
        if (not hsn or hsn == identity[1]) and (
            not q or (query and query in dm.description_key(identity[0])) or q in identity[1]
            or any(licence_query in source.licence_number.casefold() for source in records if source.licence_number)
        )
    )
    page = keys[offset:offset + limit]
    related = _similar(page, pending) if page else {}
    visible = set(page) | {candidate for ranked in related.values() for _, candidate in ranked}
    record_ids = [source.id for identity in visible for source in pending[identity]]
    links = ia._current_links(record_ids)
    overrides = set(ImportItemNameOverride.objects.filter(import_item_id__in=record_ids).values_list("import_item_id", flat=True))
    sions = dm._licence_sions(source.licence_id for identity in visible for source in groups[identity])
    rows = {}
    names_needed = set()
    for identity in visible:
        description, code = identity
        records = pending[identity]
        source = min(records, key=lambda member: (member.id in overrides, not member.reapproval, member.id))
        decision = decisions.get(identity)
        approved = bool(decision and decision.is_active and decision.status == ia.A.USER_APPROVED and decision.item_id)
        existing = {tuple(links.get(member.id, ())) for member in records}
        selected = decision.approved_item_ids if approved else list(next(iter(existing))) if len(existing) == 1 else []
        names_needed.update(selected)
        rows[identity] = {
            "key": f"{ia.exact_hash(description)}:{code}", "description": description, "hsn": code,
            "source_id": source.id, "source_revision": source.revision,
            "sions": sorted({code for member in records for code in sions.get(member.licence_id, ())}),
            "licences": sorted({member.licence_number for member in records if member.licence_number}),
            "occurrences": len(records),
            "approved_occurrences": len(groups[identity]) - len(records),
            "version": decision.version if decision else 0,
            "mixed": bool(len(existing) > 1 or any(member.id in overrides for member in records)
                          or (approved and any(not member.reapproval for member in records))),
            "approved": approved,
            "pending": True,
            "reapproval": any(member.reapproval for member in records),
            "reapproval_sources": [{"id": member.id, "revision": member.revision} for member in records
                                   if member.reapproval and member.id not in overrides],
            "item_ids": selected,
        }
    names = dict(ItemNameModel.objects.filter(pk__in=names_needed).values_list("pk", "name"))
    for row in rows.values():
        row["items"] = [{"id": pk, "name": names[pk]} for pk in row.pop("item_ids") if pk in names]

    result = []
    for identity in page:
        row = rows[identity]
        candidates = [{**rows[candidate], "similarity": score} for score, candidate in related[identity]]
        result.append({**row, "related": candidates})
    return {"rows": result, "total": len(keys), "pending_count": len(pending), "offset": offset, "limit": limit}
