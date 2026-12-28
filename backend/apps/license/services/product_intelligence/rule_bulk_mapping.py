"""Rule search and reviewed batch execution for exact import-item approvals."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import batched, islice
import json
import logging
from uuid import uuid4

from django.core.cache import cache
from django.db import transaction
from django.db.models import CharField, Exists, Func, OuterRef, Q, Value
from django.db.models.functions import Coalesce, Trim
from django.utils import timezone

from apps.core.models import ItemNameModel
from apps.license.models import ImportItemNameOverride, LicenseExportItemModel, LicenseImportItemsModel, ProductIntelAuditEvent
from apps.license.services import norm_import_mapping as nim
from apps.license.services.product_intelligence import description_mapping as dm, import_item_approval as ia
from apps.license.services.product_matching import MatchValidationError

logger = logging.getLogger(__name__)
AUDIT_ACTION = "rule_bulk_import_approval"
PAGE_SIZE = 50
BATCH_SIZE = 10
SNAPSHOT_TTL = 1800
DISPATCH_RECOVERY_SECONDS = 30
DISPATCH_MARKER_TTL = 24 * 60 * 60
LOOKUPS = {
    "contains": "icontains", "not_contains": "icontains", "equals": "iexact",
    "starts_with": "istartswith", "ends_with": "iendswith",
}


class RequestConflict(Exception):
    """The request ID already identifies another operation."""


def _records():
    return LicenseImportItemsModel.objects.annotate(
        rule_hsn=Coalesce(ia._HsnTrim("hs_code__hs_code"), Value("")),
    )


def _description(value):
    return " ".join(value.split())


def _matching(rule):
    rows = _records()
    if rule["conditions"]:
        rows = rows.alias(rule_description=Trim(Func(
            Coalesce("description", Value("")), Value(r"[[:space:] ]+"), Value(" "), Value("g"),
            function="REGEXP_REPLACE", output_field=CharField(),
        )))
        expression = Q()
        for entry in rule["conditions"]:
            operator = entry["operator"]
            condition = Q(**{f"rule_description__{LOOKUPS[operator]}": _description(entry["value"])})
            if operator == "not_contains":
                condition = ~condition
            expression = expression & condition if rule["logic"] == "and" else expression | condition
        rows = rows.filter(expression)
    if rule["hsns"]:
        operator = rule.get("hsn_operator", "equals")
        if operator != "equals":
            prefixes = Q()
            for code in rule["hsns"]:
                prefixes |= Q(rule_hsn__startswith=code)
            rows = (rows.exclude(rule_hsn="").exclude(prefixes) if operator == "not_starts_with"
                    else rows.filter(prefixes))
        else:
            rows = rows.filter(rule_hsn__in=rule["hsns"])
    if rule.get("norms"):
        rows = rows.filter(Exists(LicenseExportItemModel.objects.filter(
            license_id=OuterRef("license_id"), norm_class__norm_class__in=rule["norms"], norm_class__is_active=True,
        )))
    return rows.order_by("pk")


def _snapshot_key(user, token):
    return f"rule-bulk-import:{user.pk}:{token}"


def _get_snapshot(user, token):
    value = cache.get(_snapshot_key(user, token))
    if value is None:
        raise MatchValidationError("This search expired. Find matching items again before confirming.")
    return value


def _snapshot_data(rows):
    return {
        pk: (description, hsn, revision, licence)
        for pk, description, hsn, revision, licence in rows.values_list(
            "pk", "description", "rule_hsn", "mapping_source_revision", "license_id",
        ).iterator(chunk_size=3000)
    }


def search(user, rule):
    matched = _snapshot_data(_matching(rule))
    candidates = (LicenseImportItemsModel.objects.filter(pk__in=matched, mapping_reapproval_required=False)
                  .select_related("hs_code").only("description", "hs_code__hs_code", "legacy_mapping_version_id"))
    approved = ia.valid_links(ia.coverage(candidates), licence_ids={pk: values[3] for pk, values in matched.items()})
    records = matched
    if rule.get("norms") and matched:
        # The norm narrows the review queue. Exact approval still spans licences.
        identities = {value[:2] for value in matched.values()}
        siblings = _records().filter(description__in={desc for desc, _ in identities},
                                     rule_hsn__in={hsn for _, hsn in identities})
        records = {pk: value for pk, value in _snapshot_data(siblings).items() if value[:2] in identities}
        records.update(matched)
    token = str(uuid4())
    snapshot = {
        "visible_ids": [pk for pk in matched if pk not in approved],
        "records": records, "duplicates": Counter(values[:2] for values in records.values()), "rule": rule,
    }
    cache.set(_snapshot_key(user, token), snapshot, SNAPSHOT_TTL)
    return _page(token, snapshot, 0)


def page(user, token, offset):
    return _page(token, _get_snapshot(user, token), offset)


def _page(token, snapshot, offset):
    reviewed = snapshot["records"]
    # The server keeps the reviewed membership. Only the requested page is hydrated.
    visible_ids = snapshot.get("visible_ids", reviewed)
    ids = list(islice(visible_ids, offset, offset + PAGE_SIZE))
    rows = list(
        _records().filter(pk__in=ids).select_related("license", "hs_code").prefetch_related("items").order_by("pk"),
    )
    coverage = ia.coverage(rows)
    valid = ia.valid_links(
        coverage, include_clears=True, licence_ids={row.pk: row.license_id for row in rows},
    )
    overrides = set(ImportItemNameOverride.objects.filter(import_item_id__in=ids).values_list("import_item_id", flat=True))
    sions = dm._licence_sions(row.license_id for row in rows)
    result = []
    for row in rows:
        identity = (row.description, row.rule_hsn)
        decision = valid.get(row.pk)
        registered = coverage.get(row.pk)
        approved_items = (registered.item, *registered.additional_items.all()) if registered and registered.item_id else ()
        if row.pk in overrides:
            state = "OVERRIDE"
        elif row.mapping_reapproval_required or _source(row) != reviewed[row.pk]:
            state = "REAPPROVAL"
        elif decision:
            state = "APPROVED" if decision.item_id else "CLEARED"
        elif row.pk in coverage or not row.rule_hsn:
            state = "CONFLICT"
        else:
            state = "PENDING"
        if state == "APPROVED":
            continue
        result.append({
            "id": row.pk, "serial_number": row.serial_number, "licence_number": row.license.license_number,
            "description": row.description or "", "hsn": row.rule_hsn, "sions": sorted(sions[row.license_id]),
            "items": sorted(({"id": item.pk, "name": item.name} for item in row.items.all()), key=lambda item: item["id"]),
            "approved_items": sorted(({"id": item.pk, "name": item.name} for item in approved_items), key=lambda item: item["id"]),
            "status": state, "duplicate_count": snapshot["duplicates"].get(identity, 0),
        })
    return {"snapshot": token, "total": len(visible_ids), "offset": offset, "limit": PAGE_SIZE, "rows": result}


def _source(row):
    return row.description, row.rule_hsn, row.mapping_source_revision, row.license_id


def _receipt(user, request_id):
    return ProductIntelAuditEvent.objects.filter(
        action=AUDIT_ACTION, user=user, detail__request_id=request_id,
    ).first()


def status_for(user, request_id):
    event = _receipt(user, request_id)
    if event is None:
        raise MatchValidationError("No matching bulk approval request was found.")
    return _recover_dispatch(event, event.detail["result"])


def _response(request_id, items, status):
    return {
        "status": status, "request_id": request_id, "item": items[0], "items": items, "updated_ids": [], "approved_ids": [],
        "unchanged_ids": [], "excluded": [], "failed": [],
    }


def submit(user, payload):
    request_id = payload["request_id"]
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    with transaction.atomic():
        ia.lock_identities([(f"rule-bulk:{user.pk}:{request_id}", "")])
        event = _receipt(user, request_id)
        created = event is None
        if not created:
            if event.detail["digest"] != digest:
                raise RequestConflict("This request ID already belongs to a different confirmation.")
            result = event.detail["result"]
        else:
            event, result = _prepare(user, payload, digest)

    return _dispatch(event.pk, result) if created else _recover_dispatch(event, result)


def _recover_dispatch(event, result):
    queued_for = (timezone.now() - event.created_on).total_seconds()
    if result["status"] == "QUEUED" and queued_for >= DISPATCH_RECOVERY_SECONDS:
        return _dispatch(event.pk, result)
    return result


def _prepare(user, payload, digest):
    snapshot = _get_snapshot(user, payload["snapshot"])
    reviewed = snapshot["records"]
    ids, excluded_ids = set(payload["ids"]), set(payload["excluded_ids"])
    visible_ids = set(snapshot.get("visible_ids", reviewed))
    if not (ids | excluded_ids) <= visible_ids or ids & excluded_ids:
        raise MatchValidationError("Select records from the reviewed search results.")
    selected = visible_ids - excluded_ids if payload["mode"] == "all" else ids
    if not selected:
        raise MatchValidationError("Select at least one matching record.")
    item_ids = payload["item_ids"] if "item_ids" in payload else [payload["item_id"]]
    items = list(ItemNameModel.objects.filter(pk__in=item_ids, is_active=True).order_by("pk").values("id", "name"))
    if len(items) != len(item_ids):
        raise MatchValidationError("Choose existing, active Item Names.")
    identities = {reviewed[pk][:2] for pk in selected}
    # Freeze all exact siblings of the selection, including unselected occurrences
    # that the authoritative exact-identity approval will propagate to.
    members = [[pk, *value] for pk, value in reviewed.items() if value[:2] in identities]
    result = _response(payload["request_id"], items, "QUEUED")
    result.update(batch_count=(len(identities) + BATCH_SIZE - 1) // BATCH_SIZE, completed_batches=0)
    event = ProductIntelAuditEvent.objects.create(action=AUDIT_ACTION, user=user, detail={
        "request_id": payload["request_id"], "digest": digest, "rule": snapshot["rule"], "result": result,
        "work": {"selected": sorted(selected), "excluded": sorted(excluded_ids), "members": members,
                 "norms": snapshot["rule"].get("norms", []),
                 "visible_ids": sorted(visible_ids.intersection(pk for pk, *_ in members))},
    })
    return event, result


def _dispatch(event_id, result):
    if transaction.get_connection().in_atomic_block:
        transaction.on_commit(lambda: _publish(event_id, result), robust=True)
        return result
    return _publish(event_id, result)


def _publish(event_id, result):
    from apps.license.tasks import run_rule_bulk_mapping

    key = f"rule-bulk-dispatch:{event_id}:{result['request_id']}"
    try:
        if not cache.add(key, "publishing", timeout=DISPATCH_RECOVERY_SECONDS):
            return result
        run_rule_bulk_mapping.apply_async(args=(event_id,), retry=False)
    except Exception:
        logger.exception("Could not dispatch rule bulk approval %s", event_id)
        return _failed(event_id, "Could not queue the bulk approval. Submit a new confirmation to try again.")

    # A long queue wait is not a lost dispatch. Keep a marker once the broker has accepted it.
    transaction.on_commit(lambda: cache.set(key, "published", timeout=DISPATCH_MARKER_TTL), robust=True)
    return result


def _save_result(event, result):
    event.detail["result"] = result
    event.detail.pop("work", None)
    event.save(update_fields=["detail"])
    return result


def _fail_remaining(event, result, message):
    work = event.detail["work"]
    pending = (
        (pk for batch in work["batches"][result["completed_batches"]:] for pk in batch["selected"])
        if "batches" in work else work["selected"]
    )
    result["failed"].extend({"id": pk, "reason": message} for pk in pending)
    result.update(status="FAILED", error=message, failed_count=len(result["failed"]))
    return _save_result(event, result)


def _failed(event_id, message):
    with transaction.atomic():
        event = ProductIntelAuditEvent.objects.select_for_update().get(pk=event_id, action=AUDIT_ACTION)
        result = event.detail["result"]
        if result["status"] in ("QUEUED", "PROCESSING"):
            return _fail_remaining(event, result, message)
        return result


def _batches(work):
    groups = defaultdict(list)
    for member in work["members"]:
        groups[tuple(member[1:3])].append(member)
    selected, excluded = set(work["selected"]), set(work["excluded"])
    visible = set(work.get("visible_ids", selected))
    identities = sorted(groups, key=lambda identity: (identity[0] or "", identity[1]))
    for chunk in batched(identities, BATCH_SIZE):
        members = [member for identity in chunk for member in groups[identity]]
        ids = {member[0] for member in members}
        yield {
            "members": members, "selected": sorted(ids & selected), "excluded": sorted(ids & excluded),
            "visible_ids": sorted(ids & visible), "norms": work.get("norms", []),
        }


def run(event_id):
    try:
        while True:
            with transaction.atomic():
                event = (ProductIntelAuditEvent.objects.select_for_update(of=("self",)).select_related("user")
                         .get(pk=event_id, action=AUDIT_ACTION))
                result = event.detail["result"]
                if result["status"] in ("COMPLETED", "FAILED"):
                    return result
                user = event.user
                if not user or not user.is_active or not (user.is_superuser or user.has_any_role(["LICENSE_MANAGER"])):
                    return _fail_remaining(event, result, "Approval permission is required.")
                item_ids = _item_ids(result)
                if ItemNameModel.objects.filter(pk__in=item_ids, is_active=True).count() != len(item_ids):
                    return _fail_remaining(event, result, "A selected Item Name is no longer active.")

                if "batches" not in event.detail["work"]:
                    event.detail["work"] = {"batches": list(_batches(event.detail["work"]))}
                    result["batch_count"] = len(event.detail["work"]["batches"])
                    result["completed_batches"] = 0
                    result["status"] = "PROCESSING"
                    event.save(update_fields=["detail"])
                    continue

                batches = event.detail["work"]["batches"]
                index = result["completed_batches"]
                work = batches[index]
                _execute(work, user, result)
                newly_hidden = set(result["approved_ids"]).intersection(work["visible_ids"])
                result.update(
                    hidden_ids=sorted(set(result.get("hidden_ids", [])) | newly_hidden),
                    completed_batches=index + 1,
                    updated_count=len(result["updated_ids"]), approved_count=len(result["approved_ids"]),
                    unchanged_count=len(result["unchanged_ids"]), excluded_count=len(result["excluded"]),
                    failed_count=len(result["failed"]),
                )
                if result["completed_batches"] == result["batch_count"]:
                    result["status"] = "COMPLETED"
                    return _save_result(event, result)
                # Commit the approvals and checkpoint together before locking the next batch.
                event.save(update_fields=["detail"])
    except Exception:
        logger.exception("Rule bulk approval %s failed", event_id)
        return _failed(event_id, "Bulk approval stopped. Any completed batches were saved.")


def _item_ids(result):
    return [item["id"] for item in result.get("items", [result["item"]])]


def _execute(work, user, result):
    reviewed = {pk: (description, hsn, revision, licence) for pk, description, hsn, revision, licence in work["members"]}
    selected = set(work["selected"])
    deselected = set(work["excluded"])
    wanted, expected = defaultdict(set), defaultdict(dict)
    for pk, values in reviewed.items():
        identity = values[:2]
        expected[identity][pk] = values[2]
        if pk in selected:
            wanted[identity].add(pk)

    identities = {identity for identity in wanted if identity[1] and dm.description_key(identity[0])}
    if identities:
        ia.lock_identities((ia.exact_hash(description), hsn) for description, hsn in identities)
        ia.lock_approvals(
            {key for description, _ in identities for key in ia.identity_hashes(description)}, include_inactive=True,
        )
    # Follow the licence → source lock order used by source edits and approvals.
    ia.lock_licences({values[3] for values in reviewed.values()})
    scope = _records().filter(
        description__in={identity[0] for identity in identities}, rule_hsn__in={identity[1] for identity in identities},
    ).select_related("hs_code").order_by("pk")
    current = defaultdict(dict)
    for row in scope:
        identity = (row.description, row.rule_hsn)
        if identity in identities:
            current[identity][row.pk] = row
    exact_decisions = ia.decisions_for(identities)
    coverage = ia.coverage(row for group in current.values() for row in group.values())
    overrides = set(ImportItemNameOverride.objects.filter(
        import_item_id__in=reviewed,
    ).values_list("import_item_id", flat=True))
    stale_norm = set()
    if work.get("norms"):
        still_matching = set(_matching({"conditions": [], "hsns": [], "norms": work["norms"]})
                             .filter(pk__in=selected).order_by().values_list("pk", flat=True))
        stale_norm = selected - still_matching
    item_ids = _item_ids(result)
    if deselected:
        # Older clients sent hidden, completed rows as exclusions. A valid
        # existing approval for the requested selection will leave that row unchanged.
        approved_exclusions = {
            row.pk: approval for group in current.values() for row in group.values()
            if row.pk in deselected and not row.mapping_reapproval_required
            and (approval := coverage.get(row.pk)) and approval.approved_item_ids == item_ids
        }
        valid_exclusions = ia.valid_links(
            approved_exclusions, licence_ids={pk: reviewed[pk][3] for pk in approved_exclusions},
        )
        deselected.difference_update(valid_exclusions)
    for identity, requested in sorted(wanted.items(), key=lambda group: (group[0][0] or "", group[0][1])):
        group = current[identity]
        reason = ("A selected licence no longer matches the reviewed active SION norms. Find matches again."
                  if stale_norm.intersection(requested) else _group_exclusion(identity, group, expected[identity], reviewed, deselected))
        if reason:
            result["excluded"].extend({"id": pk, "reason": reason} for pk in sorted(requested))
            continue
        exact = exact_decisions.get(identity)
        if exact and exact.approved_item_ids != item_ids:
            result["excluded"].extend(
                {"id": pk, "reason": "An existing approved mapping has a different selection."} for pk in sorted(requested)
            )
            continue
        # Protected historic clear decisions are left outside an automatic bulk correction.
        if any(pk in coverage and not coverage[pk].item_id for pk in group):
            result["excluded"].extend(
                {"id": pk, "reason": "An existing approval deliberately clears the Item Name."} for pk in sorted(requested)
            )
            continue
        possible = requested - overrides
        if not possible:
            result["excluded"].extend(
                {"id": pk, "reason": "This record has a protected row override."} for pk in sorted(requested)
            )
            continue
        _apply_group(identity, group, expected[identity], requested, possible, user, result)


def _group_exclusion(identity, group, expected, reviewed, deselected):
    if not dm.description_key(identity[0]) or not identity[1]:
        return "An original product description and an HSN are required for exact approval."
    if deselected.intersection(expected):
        return "An occurrence of this exact Description + HSN was explicitly deselected."
    if expected.keys() != group.keys() or any(_source(row) != reviewed[pk] for pk, row in group.items()):
        return "The reviewed source or exact group changed, including a possible HSN mismatch. Find matches again."
    return ""


def _apply_group(identity, group, expected, requested, possible, user, result):
    description, hsn = identity
    anchor = min(possible)
    items = _item_ids(result)
    try:
        with transaction.atomic():
            if all(nim.can_confirm_selected(group[pk], items) for pk in possible):
                # Norm-governed lines: Confirm sets the chosen Item Name as each line's norm parent.
                for pk in sorted(possible):
                    nim.confirm_selected_parent(pk, expected[pk], items, user)
                outcome = {"applied_ids": sorted(possible), "affected_record_ids": sorted(possible), "conflict_details": []}
            else:
                outcome = ia.approve(
                    description=description, hsn=hsn, item_ids=items, user=user,
                    source=ia.A.MAPPING_WORKSPACE, workspace_source=(anchor, expected[anchor]),
                    reapproval_sources={pk: expected[pk] for pk in possible if group[pk].mapping_reapproval_required},
                    workspace_members=expected, lock_licence_rows=False, allow_multiple=True,
                )
    except (MatchValidationError, ia.ApprovalConcurrencyError) as exc:
        result["excluded"].extend({"id": pk, "reason": str(exc)} for pk in sorted(requested))
    except Exception:
        logger.exception("Exact approval failed for rule bulk source %s", anchor)
        result["failed"].extend({"id": pk, "reason": "Approval failed and the exact group was rolled back."} for pk in sorted(requested))
    else:
        updated = set(outcome["applied_ids"])
        accepted = set(outcome["affected_record_ids"])
        reasons = {entry["import_item_id"]: entry["reason"] for entry in outcome["conflict_details"]}
        result["updated_ids"].extend(sorted(updated))
        result["approved_ids"].extend(sorted(accepted))
        result["unchanged_ids"].extend(sorted(accepted - updated))
        result["excluded"].extend(
            {"id": pk, "reason": reasons.get(pk, "This record has a protected override or needs individual review.")}
            for pk in sorted(requested - accepted)
        )
