"""Read-only Item Pivot intelligence endpoints (overview / products / licences /
eligibility + Auto Plan recommendations), mounted on ``ItemPivotViewSet``.

Same filters and licence population as the classic report
(``item_pivot_selection.select_pivot_licenses``); nothing is written.
"""
from __future__ import annotations

import logging

from django.db import transaction
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from apps.accounts.permissions import ReportPermission
from apps.license.api.views.item_pivot_helpers import _safe_int
from apps.license.api.views.item_report import _ExcelPassthroughRenderer
from apps.license.services.item_pivot_intelligence import build_intelligence, recommend_for_licenses
from apps.license.services.item_pivot_intelligence_export import REC_COLUMNS, SHEETS, workbook_response as _workbook
from apps.license.services.item_pivot_selection import select_pivot_licenses

logger = logging.getLogger(__name__)

FILTER_KEYS = ("sion_norm", "company_ids", "exclude_company_ids", "license_status", "expiry_date_from", "expiry_date_to", "purchase_status")


def _filters(params) -> dict:
    values = {key: params.get(key) or None for key in FILTER_KEYS}
    values["license_status"] = values["license_status"] or "active"
    values["min_balance"] = _safe_int(params.get("min_balance"), 200)
    values["days"] = _safe_int(params.get("days"), 30)
    values["include_norm_links"] = True  # masters legitimate via ItemNameModel.norms count (multi-norm canonical masters)
    return values


class ItemPivotIntelligenceMixin:
    """Actions for ``ItemPivotViewSet``. Permission: the viewset's ReportPermission."""

    # `?format=excel` is DRF's format override: the pass-through renderer lets it reach the view.
    @action(detail=False, methods=["get"], url_path="intelligence", renderer_classes=[JSONRenderer, _ExcelPassthroughRenderer])
    def intelligence(self, request):
        data = build_intelligence(select_pivot_licenses(**_filters(request.query_params)))
        from apps.license.services.product_intelligence.propagation import refresh_open, serialise

        open_changes = [c for c in refresh_open() if c.status in ("PROPAGATING", "FAILED")]
        data["overview"]["mapping_propagation"] = {
            "open": [serialise(c) for c in open_changes[:10]], "propagating": sum(c.status == "PROPAGATING" for c in open_changes),
            "failed": sum(c.status == "FAILED" for c in open_changes)}
        if (request.query_params.get("format") or "").lower() == "excel":
            warnings = [row for row in data["eligibility"] if row["status"] in {"WARNING", "OVERPLANNED", "BLOCKED"}]
            sheets = [(title, cols, data[key]) for title, (key, cols) in SHEETS.items()]
            sheets.append(("Exceptions", SHEETS["Eligibility"][1], warnings))
            return _workbook(sheets)
        return Response(data)

    @action(detail=False, methods=["get"], url_path="recommendations", renderer_classes=[JSONRenderer, _ExcelPassthroughRenderer])
    def recommendations(self, request):
        raw = request.query_params.get("license_ids", "")
        try:
            ids = [int(v) for v in raw.split(",") if v.strip()]
        except ValueError:
            return Response({"license_ids": "Comma-separated licence ids are required."}, status=status.HTTP_400_BAD_REQUEST)
        if not ids:
            return Response({"license_ids": "At least one licence id is required."}, status=status.HTTP_400_BAD_REQUEST)
        data = recommend_for_licenses(ids, limit=25)
        if (request.query_params.get("format") or "").lower() == "excel":
            return _workbook([("Recommendations", REC_COLUMNS, data["recommendations"])])
        return Response(data)


def _job_payload(job):
    if job is None:
        return None
    return {"id": job.pk, "status": job.status, "total": job.total, "processed": job.processed, "batch_size": job.batch_size,
            "model_version": job.model_version, "metrics": job.metrics, "error": job.error, "pause_requested": job.pause_requested,
            "created_on": job.created_on.isoformat(), "finished_on": job.finished_on.isoformat() if job.finished_on else None}


def _clean_filters(raw) -> dict | None:
    """Only the report's own filter keys, as strings; anything else is rejected (None)."""
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        return None
    allowed = set(FILTER_KEYS) | {"min_balance", "days"}
    return {k: str(v) for k, v in raw.items() if k in allowed and v not in (None, "")}


def _drop_mapping_counts() -> None:
    """Import-item links changed → Mapping workspace pending counts are stale (after commit)."""
    from apps.license.services.product_intelligence.item_name_mapping import drop_counts_cache

    transaction.on_commit(drop_counts_cache, robust=True)


def _can_approve(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_superuser or user.has_any_role(["LICENSE_MANAGER"])))


class MappingWorkspaceQuerySerializer(serializers.Serializer):
    tab = serializers.ChoiceField(choices=("import", "boe", "allotment", "operational"), default="import")
    q = serializers.CharField(allow_blank=True, default="", max_length=200)
    hsn = serializers.CharField(allow_blank=True, default="", max_length=20)
    sion = serializers.CharField(allow_blank=True, default="", max_length=20)
    offset = serializers.IntegerField(min_value=0, max_value=2**63 - 201, default=0)
    limit = serializers.IntegerField(min_value=1, max_value=200, default=50)
    state = serializers.ChoiceField(choices=("pending", "confirmed"), default="pending")
    unified = serializers.BooleanField(default=False)
    select_matching = serializers.BooleanField(default=False)
    active_only = serializers.BooleanField(default=False)  # import tab: only unexpired licences



class OperationalPlanningIdentitySerializer(serializers.Serializer):
    item_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, allow_null=True)
    description = serializers.CharField(allow_blank=True, trim_whitespace=False, max_length=2000)
    hsn = serializers.CharField(allow_blank=True, max_length=20)


class OperationalPlanningReviewSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=("boe", "allotment"))
    row_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    planning_item_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class OperationalPlanningConfirmationSerializer(OperationalPlanningReviewSerializer):
    document_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    import_item_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False, allow_null=True)
    source_revision = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    identity = OperationalPlanningIdentitySerializer()
    expected_planning_item_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, allow_null=True)
    correction = serializers.BooleanField(default=False)


class OperationalDocumentSelectionSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=("boe", "allotment"))
    document_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    product_name = serializers.CharField(max_length=255, trim_whitespace=False)


class OperationalBulkSelectionSerializer(serializers.Serializer):
    documents = OperationalDocumentSelectionSerializer(many=True, allow_empty=False)
    planning_item_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    # More Item Names of the same planning group: linked to the documents' licence lines next to the main one.
    replace_existing = serializers.BooleanField(default=False)  # replace an earlier decision to another Item Name
    also_item_ids = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=2**63 - 1), required=False, default=list)
    # {extra item id: match tree or null}: saved as that member's Link rule in the main item's planning group.
    member_conditions = serializers.DictField(child=serializers.JSONField(allow_null=True), required=False, default=dict)
    preview = serializers.BooleanField(default=False)


def _mapping_workspace_counts(tab=None, count=None):
    from apps.license.services.product_intelligence.mapping_workspace import workspace_rows
    from apps.license.services.product_intelligence.operational_confirmation import pending_count

    counts = {}
    for kind in ("import", "boe", "allotment"):
        if kind == tab and count is not None:
            counts[kind] = count
        else:
            counts[kind] = workspace_rows(count_only=True) if kind == "import" else pending_count(kind)
    return counts


def _confirm_import_workspace(body, user):
    from apps.license.services.product_intelligence.mapping_workspace import pending_occurrences
    from apps.license.services import norm_import_mapping
    from apps.license.services.product_intelligence import import_item_approval as ia
    from apps.license.services.product_matching import MatchValidationError, text_score

    selected = body.get("item_ids")
    candidates = body.get("candidates", [])
    if not isinstance(selected, list) or not selected or not isinstance(candidates, list) or len(candidates) > 10:
        raise MatchValidationError("Select Item Names and at most 10 additional descriptions.")
    primary_hsn = ia.clean_hsn(body.get("hsn_code") or "")
    decisions = []
    for candidate in [body, *candidates]:
        if not isinstance(candidate, dict):
            raise MatchValidationError("Each selected source must have a description, HSN and revision.")
        description, hsn = candidate.get("description"), candidate.get("hsn_code") or ""
        source_id, revision = candidate.get("source_id"), candidate.get("source_revision")
        version = candidate.get("expected_version")
        if (not isinstance(description, str) or not isinstance(hsn, str)
                or type(source_id) is not int or source_id <= 0
                or type(revision) is not int or revision < 0 or type(version) is not int or version < 0):
            raise MatchValidationError("Each selected source must have a description, HSN and revision.")
        _, key_hash, hsn = ia._identity(description, hsn)
        if hsn != primary_hsn or (candidate is not body and text_score(body["description"], description)[0] < 76):
            raise MatchValidationError("Grouped approvals require similar descriptions and the same HSN.")
        sources = candidate.get("reapproval_sources", [])
        if (not isinstance(sources, list) or len(sources) > ia.MAX_RECORDS or any(
                not isinstance(record, dict) or type(record.get("id")) is not int or record["id"] <= 0
                or type(record.get("revision")) is not int or record["revision"] < 0 for record in sources)):
            raise MatchValidationError("The selected reapproval sources are invalid. Reload the queue and try again.")
        versions = {record["id"]: record["revision"] for record in sources}
        if len(versions) != len(sources) or versions.get(source_id, revision) != revision:
            raise MatchValidationError("The selected reapproval sources contain inconsistent versions.")
        decisions.append((key_hash, hsn, description, source_id, revision, version, versions))
    if len({(key, hsn) for key, hsn, *_ in decisions}) != len(decisions):
        raise MatchValidationError("Select each original description and HSN only once.")
    with transaction.atomic():
        ia.lock_identities((key, hsn) for key, hsn, *_ in decisions)
        ia.lock_approvals({key for _, _, description, *_ in decisions for key in ia.identity_hashes(description)},
                          include_inactive=True)
        ia.lock_matching_licences((description, hsn) for _, hsn, description, *_ in decisions)
        results = {}
        for _, hsn, description, source_id, revision, version, versions in sorted(decisions):
            norm_result = norm_import_mapping.confirm_selected_parent(source_id, revision, selected, user)
            if norm_result is not None:
                results[source_id] = norm_result
                continue
            results[source_id] = ia.approve(
                description=description, hsn=hsn, item_ids=selected, user=user,
                source=ia.A.MAPPING_WORKSPACE, expected_version=version, workspace_source=(source_id, revision),
                reapproval_sources=versions, lock_licence_rows=False, extend_sion=True, allow_multiple=True,
            )
        # Accepted rows can already have the selected links. Use queue applicability
        # after the write to determine which groups actually left the pending queue.
        pending = pending_occurrences()
    result = results[body["source_id"]]
    return {
        **result,
        "applied": sum(entry["applied"] for entry in results.values()),
        "unchanged": sum(entry["unchanged"] for entry in results.values()),
        "reapproved_ids": sorted({pk for entry in results.values() for pk in entry["reapproved_ids"]}),
        "added_sions": sorted({code for entry in results.values() for code in entry["added_sions"]}),
        "pending_count": len(pending),
        "pending_records": sum(pending.get((description, hsn), 0) for _, hsn, description, *_ in decisions),
        "decisions_changed": sum(entry["action"] != "UNCHANGED" for entry in results.values()),
        "conflicts": sum(entry["conflicts"] for entry in results.values()),
        "overridden": sum(entry["overridden"] for entry in results.values()),
        "affected_record_ids": sorted({pk for entry in results.values() for pk in entry["affected_record_ids"]}),
        "confirmed_keys": [
            f"{key}:{hsn}" for key, hsn, description, *_ in decisions
            if (description, hsn) not in pending
        ],
    }


class ItemPivotMatchingMixin:
    """Product-matching review (deterministic matcher; owner decision 2026-11-18)."""

    @action(detail=False, methods=["get"], url_path="matching")
    def matching(self, request):
        from apps.license.models import ProductMatchDecision, ProductMatchingJob
        from apps.license.services.product_matching import band_policy, matching_groups, matching_summary, suggest
        from apps.license.services.product_matching_semantic import finalise

        suggestions = finalise(suggest(matching_groups(build_intelligence(select_pivot_licenses(**_filters(request.query_params))))))
        decisions = ProductMatchDecision.objects.select_related("chosen_item", "suggested_item", "decided_by", "sion")[:200]
        job = ProductMatchingJob.objects.first()
        return Response({
            "matcher": "deterministic-v1 + local MiniLM semantic candidates", "can_approve": _can_approve(request.user),
            "summary": matching_summary(suggestions), "band_policy": band_policy(), "suggestions": suggestions, "latest_job": _job_payload(job),
            "decisions": [{
                "id": d.pk, "decision": d.decision, "source_description": d.source_description, "hsn_code": d.hsn_code,
                "sion": getattr(d.sion, "norm_class", None), "suggested_item": getattr(d.suggested_item, "name", None),
                "chosen_item": getattr(d.chosen_item, "name", None), "confidence": d.confidence, "explanation": d.explanation,
                "import_item_ids": d.import_item_ids, "previous_links": d.previous_links, "new_links": d.new_links,
                "decided_by": getattr(d.decided_by, "username", None), "decided_on": d.decided_on.isoformat(),
            } for d in decisions],
        })

    @action(detail=False, methods=["get", "post"], url_path="matching/jobs", permission_classes=[])
    def matching_jobs(self, request):
        """GET: latest jobs. POST: start a background classification job (LICENSE_MANAGER)."""
        from apps.license.models import ProductMatchingJob

        if request.method == "GET":
            if not ReportPermission().has_permission(request, self):
                return Response(status=status.HTTP_403_FORBIDDEN if request.user.is_authenticated else status.HTTP_401_UNAUTHORIZED)
            return Response({"jobs": [_job_payload(j) for j in ProductMatchingJob.objects.all()[:20]]})
        if not _can_approve(request.user):
            return Response({"detail": "Starting classification requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        if ProductMatchingJob.objects.filter(status__in=[ProductMatchingJob.QUEUED, ProductMatchingJob.RUNNING]).exists():
            return Response({"detail": "A classification job is already queued or running."}, status=status.HTTP_409_CONFLICT)
        batch = max(1, min(_safe_int((request.data or {}).get("batch_size"), 4), 8))
        filters = _clean_filters((request.data or {}).get("filters"))
        if filters is None:
            return Response({"filters": "Must be an object of report filters."}, status=status.HTTP_400_BAD_REQUEST)
        from apps.license.services.product_matching_semantic import create_job

        job = create_job(filters=filters, batch_size=batch, user=request.user)
        return Response(_job_payload(job), status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=["post"], url_path=r"matching/jobs/(?P<job_id>\d+)/(?P<command>pause|resume)", permission_classes=[])
    def matching_job_control(self, request, job_id=None, command=None):
        from apps.license.models import ProductMatchingJob

        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        job = ProductMatchingJob.objects.filter(pk=job_id).first()
        if job is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        from apps.license.services.product_matching_semantic import request_pause, resume_job

        if command == "pause":
            request_pause(job)
        else:
            resume_job(job)
        job.refresh_from_db()
        return Response(_job_payload(job))

    @action(detail=False, methods=["get"], url_path="matching/health")
    def matching_health(self, request):
        from django.core.cache import cache

        from apps.license.services import product_embedding as pe

        cached = cache.get("product_matching_health_v1")
        if cached is not None:  # the worker inspect is a broadcast — at most once per 30 s
            return Response(cached)

        try:
            files = pe.files_status()
            model = {"ok": files["onnx"]["verified"] and files["tokenizer"]["verified"], "version": pe.model_version(), **files}
        except pe.EmbeddingUnavailable as exc:
            model = {"ok": False, "error": str(exc)}
        worker = {"ok": False}
        try:
            from lmanagement.celery import app as celery_app
            replies = celery_app.control.inspect(timeout=1.0).active_queues() or {}
            consumers = [name for name, queues in replies.items() if any(q.get("name") == "matching" for q in queues)]
            worker = {"ok": bool(consumers), "consumers": consumers}
        except Exception as exc:  # noqa: BLE001 — health reports, never raises
            logger.warning("Matching worker health check failed: %s", exc)
            worker["error"] = type(exc).__name__
        payload = {"model": model, "worker": worker, "available_memory_mb": pe.available_memory_mb()}
        cache.set("product_matching_health_v1", payload, 30)
        return Response(payload)

    @action(detail=False, methods=["post"], url_path="matching/decide", permission_classes=[])
    def matching_decide(self, request):
        from apps.license.services.product_matching import MatchValidationError, decide, matching_groups, suggest

        if not _can_approve(request.user):
            return Response({"detail": "Product matching decisions require LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None:
            return Response({"detail": "A JSON object is required."}, status=status.HTTP_400_BAD_REQUEST)
        keys = body.get("source_keys") or []
        decision = body.get("decision")
        if not isinstance(keys, list) or not keys:
            return Response({"source_keys": "At least one source key is required."}, status=status.HTTP_400_BAD_REQUEST)
        if not all(isinstance(k, str) for k in keys) or decision not in {"APPROVED", "REJECTED", "DIFFERENT"}:
            return Response({"detail": "source_keys must be strings and decision APPROVED / REJECTED / DIFFERENT."}, status=status.HTTP_400_BAD_REQUEST)
        clean = _clean_filters(body.get("filters"))
        if clean is None:
            return Response({"filters": "Must be an object of report filters."}, status=status.HTTP_400_BAD_REQUEST)
        # Recompute server-side: the client can never approve something the validator would not.
        filters = _filters(clean)
        from apps.license.services.product_matching_semantic import finalise
        wanted = set(keys)
        groups = [g for g in matching_groups(build_intelligence(select_pivot_licenses(**filters))) if g["source_key"] in wanted]
        raw = suggest(groups)
        evaluators = {r["source_key"]: r["_evaluate"] for r in raw if "_evaluate" in r}
        by_key = {s["source_key"]: s for s in finalise(raw)}
        missing = [k for k in keys if k not in by_key]
        if missing:
            return Response({"source_keys": f"Unknown or already resolved: {missing[:5]}"}, status=status.HTTP_400_BAD_REQUEST)
        item_id = body.get("item_id")
        if item_id is not None and (not isinstance(item_id, int) or isinstance(item_id, bool) or item_id <= 0):
            return Response({"item_id": "Must be an Item Name id."}, status=status.HTTP_400_BAD_REQUEST)
        raw_ids = body.get("item_ids") or {}
        if not isinstance(raw_ids, dict) or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in raw_ids.values()):
            return Response({"item_ids": "Must map each source key to an Item Name id."}, status=status.HTTP_400_BAD_REQUEST)
        item_ids = {str(k): v for k, v in raw_ids.items()}
        if decision == "APPROVED":
            # Mapping workspace spec (2026-11-19): a suggestion is never an approval — every approved source carries an
            # explicitly selected Item Name id (``item_id`` for one key, ``item_ids`` per key for bulk).
            unpicked = [k for k in keys if not (item_ids.get(k) or (item_id and len(keys) == 1))]
            if unpicked:
                return Response({"detail": f"Select an Item Name for every approved entry ({len(unpicked)} without one)."}, status=status.HTTP_400_BAD_REQUEST)
            multi = [k for k in keys if len(keys) > 1 and len(by_key[k].get("segments") or []) > 1]
            if multi:
                return Response({"detail": "Multi-product descriptions are approved individually, never in bulk."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rows = decide(suggestions=[by_key[k] for k in keys], decision=decision, user=request.user,
                          item_id=item_id if len(keys) == 1 else None, item_ids=item_ids, bulk=len(keys) > 1, evaluators=evaluators,
                          replace_links=body.get("replace_links") is True)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response({"recorded": [r.pk for r in rows], "decision": decision,
                         "alias_skipped": [{"decision_id": r.pk, "reason": r.alias_skipped} for r in rows if getattr(r, "alias_skipped", None)]},
                        status=status.HTTP_201_CREATED)


class ItemPivotMultiProductMixin:
    """Multi-product selection and final classification (owner spec 2026-11-19)."""

    @action(detail=False, methods=["post"], url_path="matching/decide-products", permission_classes=[])
    def matching_decide_products(self, request):
        from apps.license.services.product_intelligence.multi_product import SelectionRejected, decide_products
        from apps.license.services.product_matching import MatchValidationError, matching_groups, suggest

        if not _can_approve(request.user):
            return Response({"detail": "Product classification requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data or {}
        key, selections = body.get("source_key"), body.get("selections")
        if not isinstance(key, str) or not isinstance(selections, list) or not all(isinstance(x, dict) for x in selections):
            return Response({"detail": "source_key (string) and selections (list of {index | phrase, item_id}) are required."}, status=status.HTTP_400_BAD_REQUEST)
        clean = _clean_filters(body.get("filters"))
        if clean is None:
            return Response({"filters": "Must be an object of report filters."}, status=status.HTTP_400_BAD_REQUEST)
        # Recompute server-side: detected products, SION / HSN / entitlement context come from the data, never the client.
        groups = [g for g in matching_groups(build_intelligence(select_pivot_licenses(**_filters(clean)))) if g["source_key"] == key]
        rows = [r for r in suggest(groups) if r.get("segments")]
        if not rows:
            return Response({"detail": "Unknown source, or its description does not list several products."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = decide_products(suggestion=rows[0], selections=selections, user=request.user, partial=body.get("partial") is True,
                                     clear=body.get("clear") is True)
        except SelectionRejected as exc:
            return Response({"detail": str(exc), "results": [r.as_dict() for r in exc.results]}, status=status.HTTP_400_BAD_REQUEST)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="matching/masters")
    def matching_masters(self, request):
        """Active canonical masters legitimate for a SION (searchable), for manual selection."""
        from django.db.models import Q

        from apps.core.models import ItemNameModel

        sion = (request.query_params.get("sion") or "").strip()
        q = (request.query_params.get("q") or "").strip()
        rows = ItemNameModel.objects.filter(is_active=True)
        if sion:
            rows = rows.filter(Q(norms__norm_class=sion) | Q(norms__isnull=True, sion_norm_class__norm_class=sion))
        if q:
            rows = rows.filter(name__icontains=q)
        return Response({"masters": [{"item_id": pk, "name": name} for pk, name in rows.distinct().order_by("name").values_list("pk", "name")[:200]]})


class ItemPivotConsolidationMixin:
    """Bulk canonical-product consolidation: preview → apply (selected eligible groups) → revert (owner request 2026-11-19)."""

    @action(detail=False, methods=["get"], url_path="matching/consolidation")
    def matching_consolidation(self, request):
        from apps.license.services.product_intelligence.consolidation import batches, preview
        from apps.license.services.product_matching import MatchValidationError

        sion, target = (request.query_params.get("sion") or "").strip(), _safe_int(request.query_params.get("target_id"), 0)
        if not sion or not target:
            return Response({"detail": "sion and target_id are required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            data = preview(sion=sion, target_id=target)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({**data, "can_apply": _can_approve(request.user), "batches": batches() if _can_approve(request.user) else []})

    @action(detail=False, methods=["post"], url_path="matching/consolidation/apply", permission_classes=[])
    def matching_consolidation_apply(self, request):
        from apps.license.services.product_intelligence.consolidation import apply
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Bulk consolidation requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data or {}
        keys = body.get("keys")
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            return Response({"keys": "A list of candidate group keys is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = apply(sion=str(body.get("sion") or ""), target_id=_safe_int(body.get("target_id"), 0), keys=keys,
                           user=request.user, reason=str(body.get("reason") or ""))
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="matching/consolidation/revert", permission_classes=[])
    def matching_consolidation_revert(self, request):
        from apps.license.services.product_intelligence.consolidation import revert
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        try:
            result = revert(batch=str((request.data or {}).get("batch") or ""), user=request.user)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result)


class ItemPivotMappingChangeMixin:
    """Mapping-change versions, propagation status, impact report and retry (Part 15)."""

    @action(detail=False, methods=["get"], url_path="matching/mapping-changes")
    def mapping_changes(self, request):
        from apps.license.models import MappingChange
        from apps.license.services.product_intelligence.propagation import refresh_open, serialise

        refresh_open()
        rows = MappingChange.objects.select_related("created_by")[:100]
        return Response({"changes": [serialise(c) for c in rows], "can_retry": _can_approve(request.user)})

    @action(detail=False, methods=["get"], url_path=r"matching/mapping-changes/(?P<version>\d+)")
    def mapping_change_impact(self, request, version=None):
        from apps.license.models import MappingChange
        from apps.license.services.product_intelligence.propagation import impact

        change = MappingChange.objects.select_related("created_by").filter(pk=version).first()
        if change is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(impact(change))

    @action(detail=False, methods=["post"], url_path=r"matching/mapping-changes/(?P<version>\d+)/retry", permission_classes=[])
    def mapping_change_retry(self, request, version=None):
        from apps.license.models import MappingChange
        from apps.license.services.product_intelligence.propagation import retry, serialise

        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        change = MappingChange.objects.filter(pk=version).first()
        if change is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(serialise(retry(change, user=request.user)))


class ItemPivotItemNameMappingMixin:
    """Mapping workspace (owner spec 2026-11-19): BOE / allotment description → Item Name queues, approval, history and
    pending counts. Same ``ItemNameModel`` master as licence import items (``matching`` / ``matching/decide``).
    Reads: the viewset's ReportPermission. Writes: LICENSE_MANAGER."""

    @action(detail=False, methods=["get"], url_path="matching/item-name-mapping/counts")
    def item_name_mapping_counts(self, request):
        from apps.license.services.product_intelligence.item_name_mapping import counts

        return Response(counts())

    @action(detail=False, methods=["get"], url_path="matching/item-name-mapping/import/dictionary-stats")
    def item_name_mapping_dictionary_stats(self, request):
        """Development-only registry status; 404 in production (explicit DJANGO_ENVIRONMENT, never DEBUG)."""
        from django.http import Http404
        from apps.license.services.product_intelligence.dictionary_stats import dictionary_enabled, dictionary_stats

        if not dictionary_enabled():
            raise Http404
        return Response(dictionary_stats())

    @action(detail=False, methods=["get"], url_path=r"matching/item-name-mapping/(?P<kind>import|boe|allotment)/history")
    def item_name_mapping_history(self, request, kind=None):
        from apps.license.services.product_intelligence.item_name_mapping import history

        params = request.query_params
        return Response(history(kind, offset=_safe_int(params.get("offset"), 0), limit=_safe_int(params.get("limit"), 50)))

    @action(detail=False, methods=["get"], url_path="matching/item-name-mapping/import/approved")
    def item_name_mapping_import_approved(self, request):
        """Active licence import item mappings (Approved Mappings table) — ``?q&offset&limit``."""
        from apps.license.services.product_intelligence.item_name_mapping import import_approved

        params = request.query_params
        data = import_approved(q=(params.get("q") or "").strip()[:200], offset=_safe_int(params.get("offset"), 0), limit=_safe_int(params.get("limit"), 50))
        return Response({**data, "can_undo": _can_approve(request.user)})

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/import/approved/(?P<decision_id>\d+)/undo", permission_classes=[])
    def item_name_mapping_import_undo(self, request, decision_id=None):
        """Undo one active licence import item approval: the records return to Pending (idempotent, audited)."""
        from apps.license.services.product_intelligence.item_name_mapping import undo_import_approval
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Undoing a mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        try:
            result = undo_import_approval(decision_id=int(decision_id), user=request.user)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result, status=status.HTTP_200_OK)

    # --- Licence import description mappings (map each unique description once; applied to all + future records) ---

    @action(detail=False, methods=["get"], url_path="matching/item-name-mapping/import/descriptions")
    def import_description_list(self, request):
        """``?filters=`` JSON — nested groups in the Licence Planning rule shape ``{operator: "AND"|"OR", conditions: [{field, op,
        value} | <group>]}`` (``ALL`` / ``ANY`` aliases, optional ``groups`` list; the flat ``{logic, conditions}`` form is accepted).
        Filters select rows only — never a mapping identity."""
        import json

        from apps.license.services.product_intelligence.description_filters import FilterError, clean_filters
        from apps.license.services.product_intelligence.description_mapping import descriptions

        p = request.query_params
        raw = p.get("filters") or ""
        if len(raw) > 8000:
            return Response({"filters": "Filters are too long."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            filters = clean_filters(json.loads(raw) if raw else None)
        except (FilterError, ValueError, TypeError, RecursionError) as exc:
            return Response({"filters": str(exc) or "Invalid filters."}, status=status.HTTP_400_BAD_REQUEST)
        data = descriptions(q=(p.get("q") or "").strip()[:200], status=(p.get("status") or "").strip().upper()[:20], sion=(p.get("sion") or "").strip()[:20],
                            offset=_safe_int(p.get("offset"), 0), limit=_safe_int(p.get("limit"), 50), filters=filters)
        return Response({**data, "can_apply": _can_approve(request.user)})

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/import/descriptions/bulk/(?P<step>preview|apply)", permission_classes=[])
    def import_description_bulk(self, request, step=None):
        """Bulk update. Body: ``{mode: "filter"|"keys", filters?, keys?, item_ids?, fingerprint?}``. ``preview`` returns the
        exact target set (+ fingerprint); ``apply`` REPLACEs each target description's mapping independently and refuses if
        the target set no longer matches the confirmed fingerprint. LICENSE_MANAGER."""
        from apps.license.services.product_intelligence import description_bulk
        from apps.license.services.product_intelligence.description_filters import FilterError
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Item Name mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None:
            return Response({"detail": "A JSON object is required."}, status=status.HTTP_400_BAD_REQUEST)
        keys = body.get("keys")
        criteria = {name: str(body.get(name) or "")[:200] for name in ("status", "q", "sion")}
        if keys is not None and (not isinstance(keys, list) or len(keys) > description_bulk.MAX_BULK):
            return Response({"keys": f"Up to {description_bulk.MAX_BULK} descriptions."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            if step == "preview":
                return Response(description_bulk.preview(mode=body.get("mode"), filters=body.get("filters"), keys=keys, **criteria))
            result = description_bulk.execute(mode=body.get("mode"), filters=body.get("filters"), keys=keys, item_ids=body.get("item_ids"),
                                              fingerprint=body.get("fingerprint"), user=request.user, **criteria)
        except (MatchValidationError, FilterError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        written = any(e.get("applied") or e.get("action") in ("CREATE", "REPLACE") for e in result["succeeded"])
        return Response(result, status=status.HTTP_201_CREATED if written else status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="matching/item-name-mapping/import/descriptions/save", permission_classes=[])
    def import_description_save(self, request):
        """Body: ``{description, item_ids: [id, …], expected_version?}`` — create or REPLACE the mapping for that exact
        (normalised) description and apply it to every existing licence import item with it. LICENSE_MANAGER."""
        from apps.license.services.product_intelligence.description_mapping import save_mapping
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Item Name mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None or not isinstance(body.get("description"), str):
            return Response({"detail": "A JSON object with the original description is required."}, status=status.HTTP_400_BAD_REQUEST)
        expected = body.get("expected_version")
        if expected is not None and (not isinstance(expected, int) or isinstance(expected, bool)):
            return Response({"expected_version": "Must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = save_mapping(description=body["description"], item_ids=body.get("item_ids"), user=request.user, expected_version=expected,
                                  require_version=True)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/import/descriptions/(?P<mapping_id>\d+)/reapply", permission_classes=[])
    def import_description_reapply(self, request, mapping_id=None):
        from apps.license.services.product_intelligence.description_mapping import reapply
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Item Name mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        try:
            return Response(reapply(int(mapping_id), user=request.user))
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    # --- Global Description + HSN approvals (owner amendment 2026-11-20) -------------------------------------------

    @action(detail=False, methods=["get"], url_path="matching/item-name-mapping/import/approvals")
    def import_approval_list(self, request):
        """Approved / cleared Description + HSN combinations — ``?q&status=APPROVED|CLEARED|REVOKED&offset&limit``."""
        from apps.license.services.product_intelligence.import_item_approval import listing

        p = request.query_params
        if p.get("view") == "workspace":
            from apps.license.services.product_intelligence import operational_mapping
            from apps.license.services.product_intelligence.mapping_workspace import workspace_rows
            from apps.license.services.product_intelligence.operational_confirmation import pending_rows

            query = MappingWorkspaceQuerySerializer(data=p)
            query.is_valid(raise_exception=True)
            tab = query.validated_data["tab"]
            options = {field: query.validated_data[field] for field in ("q", "hsn", "offset", "limit")}
            if tab == "operational":
                if query.validated_data["select_matching"]:
                    if not _can_approve(request.user):
                        return Response({"detail": "Bulk selection requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
                    documents = operational_mapping.select_matching(q=options["q"], limit=None)
                    return Response({"documents": documents})
                data = operational_mapping.workspace_rows(
                    q=options["q"], offset=options["offset"], limit=options["limit"], state=query.validated_data["state"],
                )
                data["counts"]["import"] = workspace_rows(count_only=True)
                return Response({**data, "can_apply": _can_approve(request.user)})
            if tab == "import":
                data = workspace_rows(**options, sion=query.validated_data["sion"].strip(), active_only=query.validated_data["active_only"])
                count = data.pop("pending_count")
                if query.validated_data["unified"]:
                    return Response({
                        **data, "counts": {"import": count, **operational_mapping.pending_counts()},
                        "can_apply": _can_approve(request.user),
                    })
            else:
                data = pending_rows(tab, **options)
                count = data["total"] if not (options["q"] or options["hsn"]) else None
            return Response({**data, "counts": _mapping_workspace_counts(tab, count), "can_apply": _can_approve(request.user)})
        data = listing(q=(p.get("q") or "").strip()[:200], status=(p.get("status") or "").strip()[:20],
                       offset=_safe_int(p.get("offset"), 0), limit=_safe_int(p.get("limit"), 50))
        return Response({**data, "can_apply": _can_approve(request.user)})

    @action(detail=False, methods=["get", "post"], url_path="matching/item-name-mapping/import/rule-bulk/search", permission_classes=[])
    def import_rule_bulk_search(self, request):
        from apps.license.api.serializers.rule_bulk_mapping import RulePageSerializer, RuleSearchSerializer
        from apps.license.services.product_intelligence import rule_bulk_mapping
        from apps.license.services.product_matching import MatchValidationError

        user = request.user
        if not user.is_authenticated or not (user.is_superuser or user.has_any_role(ReportPermission.required_roles_for_read)):
            return Response({"detail": "Report access is required."}, status=status.HTTP_403_FORBIDDEN)
        if request.method == "POST":
            serializer = RuleSearchSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            result = rule_bulk_mapping.search(request.user, serializer.validated_data)
        else:
            serializer = RulePageSerializer(data=request.query_params)
            serializer.is_valid(raise_exception=True)
            options = serializer.validated_data
            try:
                result = rule_bulk_mapping.page(request.user, str(options["snapshot"]), options["offset"])
            except MatchValidationError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({**result, "can_apply": _can_approve(request.user)})

    @action(detail=False, methods=["get", "post"], url_path="matching/item-name-mapping/import/rule-bulk/apply", permission_classes=[])
    def import_rule_bulk_apply(self, request):
        from apps.license.api.serializers.rule_bulk_mapping import RuleConfirmationSerializer, RuleRequestSerializer
        from apps.license.services.product_intelligence import rule_bulk_mapping
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Bulk approval requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        if request.method == "POST":
            serializer = RuleConfirmationSerializer(data=request.data)
        else:
            serializer = RuleRequestSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            if request.method == "POST":
                result = rule_bulk_mapping.submit(request.user, serializer.validated_data)
            else:
                result = rule_bulk_mapping.status_for(request.user, str(serializer.validated_data["request_id"]))
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except rule_bulk_mapping.RequestConflict as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        response_status = (
            status.HTTP_202_ACCEPTED if request.method == "POST" and result["status"] in ("QUEUED", "PROCESSING")
            else status.HTTP_200_OK
        )
        return Response(result, status=response_status)

    @action(detail=False, methods=["post"], url_path="matching/item-name-mapping/import/approvals/save", permission_classes=[])
    def import_approval_save(self, request):
        """Save a Description + HSN approval as LICENSE_MANAGER.

        Multi-name requests use `item_ids` and add missing SION associations
        for compatible rows. Legacy `item_id` requests keep their validation.
        An empty list or a null legacy ID clears the approval's links.
        """
        from apps.license.models import ImportItemMappingApproval
        from apps.license.services.product_intelligence import import_item_approval as ia
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Item Name mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None or not isinstance(body.get("description"), str) or not isinstance(body.get("hsn_code", ""), (str, type(None))):
            return Response({"detail": "A JSON object with the description and HSN code is required."}, status=status.HTTP_400_BAD_REQUEST)
        if "item_ids" in body and ("item_id" in body or not isinstance(body["item_ids"], list)):
            return Response({"detail": "Supply item_ids as an array or item_id as a single value."}, status=status.HTTP_400_BAD_REQUEST)
        expected = body.get("expected_version")
        if expected is not None and (not isinstance(expected, int) or isinstance(expected, bool)):
            return Response({"expected_version": "Must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            if body.get("workspace") is True:
                result = _confirm_import_workspace(body, request.user)
            else:
                result = ia.approve(description=body["description"], hsn=body.get("hsn_code") or "", item_id=body.get("item_id"),
                                    item_ids=body.get("item_ids"), user=request.user,
                                    source=ImportItemMappingApproval.MAPPING_WORKSPACE, expected_version=expected,
                                    extend_sion="item_ids" in body)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ia.ApprovalConcurrencyError as exc:
            return Response({"detail": str(exc), "version": exc.version}, status=status.HTTP_409_CONFLICT)
        _drop_mapping_counts()
        if body.get("workspace") is True:
            result["counts"] = _mapping_workspace_counts("import", result["pending_count"])
        return Response(result, status=status.HTTP_201_CREATED if result["action"] != "UNCHANGED" else status.HTTP_200_OK)

    @action(detail=False, methods=["get", "post"], url_path="matching/item-name-mapping/import/approvals/confirm-product",
            permission_classes=[])
    def import_approval_confirm_product(self, request):
        from apps.license.services.product_intelligence.operational_confirmation import OperationalConfirmationConflict, confirm
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Product confirmation requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data
        if request.method == "GET" or (isinstance(body, dict) and body.get("bulk") is True):
            from apps.license.services.product_intelligence import operational_mapping

            preview = request.method == "GET"
            selected = not preview and "documents" in body
            if preview:
                payload = OperationalPlanningReviewSerializer(data=request.query_params)
            elif selected:
                payload = OperationalBulkSelectionSerializer(data=body)
            else:
                payload = OperationalPlanningConfirmationSerializer(data=body)
            payload.is_valid(raise_exception=True)
            try:
                if preview:
                    result = operational_mapping.review(**payload.validated_data)
                elif selected:
                    result = operational_mapping.confirm_selection(user=request.user, **payload.validated_data)
                else:
                    result = operational_mapping.confirm(user=request.user, **payload.validated_data)
            except MatchValidationError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            except OperationalConfirmationConflict as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
            return Response(result)
        fields = ("row_id", "approval_id", "approval_version", "import_item_id", "document_id", "source_revision")
        if (not isinstance(body, dict) or body.get("kind") not in ("boe", "allotment")
                or any(type(body.get(field)) is not int or body[field] < (0 if field == "source_revision" else 1)
                       for field in fields)):
            return Response({"detail": "Supply the source, document and current approval details."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = confirm(body["kind"], user=request.user, **{field: body[field] for field in fields})
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except OperationalConfirmationConflict as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response({**result, "counts": _mapping_workspace_counts()})

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/import/approvals/(?P<approval_id>\d+)/revoke", permission_classes=[])
    def import_approval_revoke(self, request, approval_id=None):
        from apps.license.services.product_intelligence import import_item_approval as ia
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Item Name mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        try:
            result = ia.revoke(int(approval_id), request.user)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result)

    @action(detail=False, methods=["get"], url_path=r"matching/item-name-mapping/import/approvals/(?P<approval_id>\d+)/history")
    def import_approval_history(self, request, approval_id=None):
        from apps.license.services.product_intelligence import import_item_approval as ia
        from apps.license.services.product_matching import MatchValidationError

        try:
            return Response({"events": ia.history(int(approval_id))})
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)

    # --- BOE Product Name / Allotment Item Name → Planning Target Item (saved name mappings) ------------------------

    @action(detail=False, methods=["get"], url_path=r"matching/item-name-mapping/(?P<kind>boe|allotment)/names")
    def source_name_list(self, request, kind=None):
        """One row per unique (strictly normalised) BOE Product Name / Allotment Item Name. ``?filters=`` as for
        import descriptions (field ``description`` = the name); ``?status`` / ``?q`` / ``?offset`` / ``?limit``."""
        import json

        from apps.license.services.product_intelligence.description_filters import FilterError, clean_filters
        from apps.license.services.product_intelligence.source_name_mapping import names

        p = request.query_params
        raw = p.get("filters") or ""
        if len(raw) > 8000:
            return Response({"filters": "Filters are too long."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            filters = clean_filters(json.loads(raw) if raw else None)
        except (FilterError, ValueError, TypeError, RecursionError) as exc:
            return Response({"filters": str(exc) or "Invalid filters."}, status=status.HTTP_400_BAD_REQUEST)
        data = names(kind, q=(p.get("q") or "").strip()[:200], status=(p.get("status") or "").strip().upper()[:20],
                     offset=_safe_int(p.get("offset"), 0), limit=_safe_int(p.get("limit"), 50), filters=filters)
        return Response({**data, "can_apply": _can_approve(request.user)})

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/(?P<kind>boe|allotment)/names/save", permission_classes=[])
    def source_name_save(self, request, kind=None):
        """Body: ``{name, target_id, expected_version?}`` — create or REPLACE the mapping for that exact name and apply it
        to every existing record with it (and future ones automatically). LICENSE_MANAGER."""
        from apps.license.services.product_intelligence.source_name_mapping import save_mapping
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Planning target mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None or not isinstance(body.get("name"), str):
            return Response({"detail": "A JSON object with the original name is required."}, status=status.HTTP_400_BAD_REQUEST)
        expected = body.get("expected_version")
        if expected is not None and (not isinstance(expected, int) or isinstance(expected, bool)):
            return Response({"expected_version": "Must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = save_mapping(kind=kind, name=body["name"], target_id=body.get("target_id"), user=request.user, expected_version=expected,
                                  require_version=True)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/(?P<kind>boe|allotment)/names/(?P<mapping_id>\d+)/reapply",
            permission_classes=[])
    def source_name_reapply(self, request, kind=None, mapping_id=None):
        from apps.license.services.product_intelligence.source_name_mapping import reapply
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Planning target mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        try:
            result = reapply(kind, int(mapping_id), user=request.user)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        return Response(result)

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/(?P<kind>boe|allotment)/names/bulk/(?P<step>preview|apply)",
            permission_classes=[])
    def source_name_bulk(self, request, kind=None, step=None):
        """Body: ``{mode: "filter"|"keys", filters?, keys?, status?, q?, target_id?, fingerprint?}`` — same preview →
        confirm → apply contract as the import description bulk update; every name gets its own mapping. LICENSE_MANAGER."""
        from apps.license.services.product_intelligence import source_name_mapping as snm
        from apps.license.services.product_intelligence.description_filters import FilterError
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Planning target mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None:
            return Response({"detail": "A JSON object is required."}, status=status.HTTP_400_BAD_REQUEST)
        keys = body.get("keys")
        criteria = {name: str(body.get(name) or "")[:200] for name in ("status", "q")}
        if keys is not None and (not isinstance(keys, list) or len(keys) > snm.MAX_BULK):
            return Response({"keys": f"Up to {snm.MAX_BULK} names."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            if step == "preview":
                return Response(snm.bulk_preview(kind, mode=body.get("mode"), filters=body.get("filters"), keys=keys, **criteria))
            result = snm.bulk_execute(kind, mode=body.get("mode"), filters=body.get("filters"), keys=keys, target_id=body.get("target_id"),
                                      fingerprint=body.get("fingerprint"), user=request.user, **criteria)
        except (MatchValidationError, FilterError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _drop_mapping_counts()
        written = any(e.get("applied") or e.get("action") in ("CREATE", "REPLACE") for e in result["succeeded"])
        return Response(result, status=status.HTTP_201_CREATED if written else status.HTTP_200_OK)

    @action(detail=False, methods=["get"], url_path=r"matching/item-name-mapping/(?P<kind>boe|allotment)")
    def item_name_mapping_queue(self, request, kind=None):
        from apps.license.services.product_intelligence.item_name_mapping import queue

        params = request.query_params
        data = queue(kind, q=(params.get("q") or "").strip()[:200], offset=_safe_int(params.get("offset"), 0), limit=_safe_int(params.get("limit"), 50))
        return Response({**data, "can_apply": _can_approve(request.user)})

    @action(detail=False, methods=["post"], url_path=r"matching/item-name-mapping/(?P<kind>boe|allotment)/apply", permission_classes=[])
    def item_name_mapping_apply(self, request, kind=None):
        """Body: ``{record_ids, item_id}`` (one entry) or ``{entries: [{record_ids, item_id}, ...]}`` (bulk — every
        entry carries its own selected Item Name id). All-or-nothing."""
        from apps.license.services.product_intelligence.item_name_mapping import apply_entries
        from apps.license.services.product_matching import MatchValidationError

        if not _can_approve(request.user):
            return Response({"detail": "Item Name mapping requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data if isinstance(request.data, dict) else None
        if body is None:
            return Response({"detail": "A JSON object is required."}, status=status.HTTP_400_BAD_REQUEST)
        raw = body.get("entries") if "entries" in body else [{"record_ids": body.get("record_ids"), "item_id": body.get("item_id")}]

        def _ints(v):
            return isinstance(v, list) and bool(v) and all(isinstance(i, int) and not isinstance(i, bool) for i in v)

        if (not isinstance(raw, list) or not raw or len(raw) > 200
                or not all(isinstance(e, dict) and _ints(e.get("record_ids")) and isinstance(e.get("item_id"), int)
                           and not isinstance(e.get("item_id"), bool) for e in raw)):
            return Response({"entries": "Each entry needs a list of record ids and its own selected Item Name id."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = apply_entries(kind=kind, entries=raw, user=request.user, reason=str(body.get("reason") or ""))
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result, status=status.HTTP_201_CREATED)


def _model_payload(m):
    return {"id": m.pk, "version": m.version, "status": m.status, "algorithm": m.algorithm, "dataset": m.dataset.version,
            "metrics": m.metrics, "comparison": m.comparison, "notes": m.notes, "feature_names": m.feature_names,
            "trained_on": m.trained_on.isoformat(), "promoted_on": m.promoted_on.isoformat() if m.promoted_on else None,
            "trained_by": getattr(m.trained_by, "username", None)}


class ProductIntelligenceMixin:
    """Product Intelligence administration, alias registry and the reusable resolver (owner spec 2026-11-19)."""

    @action(detail=False, methods=["get"], url_path="matching/admin")
    def matching_admin(self, request):
        from django.core.cache import cache

        from apps.license.models import ProductAlias, ProductIntelAuditEvent, ProductIntelDataset, ProductIntelModel
        from apps.license.services.product_intelligence import knowledge, lifecycle

        key = knowledge.inventory_cache_key()
        inventory = cache.get(key)
        # A forced refresh scans four source tables — managers only; everyone else gets the cached copy.
        if inventory is None or (request.query_params.get("refresh") == "1" and _can_approve(request.user)):
            inventory = knowledge.inventory()
            cache.set(key, inventory, 600)
        active = ProductIntelModel.objects.filter(status=ProductIntelModel.ACTIVE).select_related("dataset").first()
        labels = cache.get(key + ":labels")
        if labels is None:
            labels = [{"label": x["label"]} for x in knowledge.verified_labels()]
            cache.set(key + ":labels", labels, 60)
        last_ds = ProductIntelDataset.objects.first()
        return Response({
            "can_manage": _can_approve(request.user), "inventory": inventory,
            "labels": {"verified": len(labels), "positive": sum(1 for x in labels if x["label"] == 1),
                       "negative": sum(1 for x in labels if x["label"] == 0),
                       "required": {"total": lifecycle.MIN_LABELS, "per_class": lifecycle.MIN_PER_CLASS},
                       "new_since_last_dataset": max(0, len(labels) - (last_ds.label_count if last_ds else 0))},
            "active_model": _model_payload(active) if active else None, "promotion_gate": lifecycle.PROMOTION_GATE,
            "models": [_model_payload(m) for m in ProductIntelModel.objects.select_related("dataset", "trained_by")[:20]],
            "datasets": [{"id": d.pk, "version": d.version, "observations": d.observation_count, "unique": d.unique_description_count,
                          "labels": d.label_count, "sha256": d.sha256, "summary": d.summary, "created_on": d.created_on.isoformat()}
                         for d in ProductIntelDataset.objects.all()[:10]],
            "aliases": ProductAlias.objects.filter(is_active=True).count(),
            # The audit trail (usernames, details) is for managers only.
            "events": [{"id": e.pk, "action": e.action, "detail": e.detail, "user": getattr(e.user, "username", None), "on": e.created_on.isoformat()}
                       for e in ProductIntelAuditEvent.objects.select_related("user")[:30]] if _can_approve(request.user) else [],
        })

    @action(detail=False, methods=["post"], url_path="matching/admin/train", permission_classes=[])
    def matching_admin_train(self, request):
        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        from apps.license.services.product_intelligence.lifecycle import TrainingRequestError, request_training

        raw = (request.data or {}).get("train", True)
        train = raw if isinstance(raw, bool) else str(raw).strip().lower() in {"1", "true", "yes"}
        try:
            task_id = request_training(user=request.user, train=train)
        except TrainingRequestError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)
        return Response({"task_id": task_id, "train": train}, status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=["post"], url_path=r"matching/admin/models/(?P<model_id>\d+)/(?P<command>promote|reject)", permission_classes=[])
    def matching_admin_model(self, request, model_id=None, command=None):
        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        from apps.license.models import ProductIntelModel
        from apps.license.services.product_intelligence import lifecycle

        model = ProductIntelModel.objects.select_related("dataset").filter(pk=model_id).first()
        if model is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            model = lifecycle.promote(model, user=request.user) if command == "promote" else lifecycle.reject(model, user=request.user)
        except lifecycle.LifecycleError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_model_payload(model))

    @action(detail=False, methods=["post"], url_path="matching/admin/rollback", permission_classes=[])
    def matching_admin_rollback(self, request):
        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        from apps.license.services.product_intelligence import lifecycle

        try:
            target = lifecycle.rollback(user=request.user)
        except lifecycle.LifecycleError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"active_model": _model_payload(target) if target else None})

    @action(detail=False, methods=["get", "post"], url_path="matching/aliases", permission_classes=[])
    def matching_aliases(self, request):
        from apps.license.models import ProductAlias
        from apps.license.services.product_intelligence.aliases import create_alias
        from apps.license.services.product_matching import MatchValidationError

        if request.method == "GET":
            if not ReportPermission().has_permission(request, self):
                return Response(status=status.HTTP_403_FORBIDDEN if request.user.is_authenticated else status.HTTP_401_UNAUTHORIZED)
            q = (request.query_params.get("q") or "").strip()
            rows = ProductAlias.objects.filter(is_active=True).select_related("item", "sion", "created_by")
            if q:
                rows = rows.filter(normalized_alias__icontains=q.lower()) | rows.filter(item__name__icontains=q)
            return Response({"aliases": [{"id": a.pk, "alias": a.alias_text, "normalised": a.normalized_alias, "item_id": a.item_id, "item": a.item.name,
                                          "sion": getattr(a.sion, "norm_class", None), "source": a.source, "decision_id": a.decision_id,
                                          "created_by": getattr(a.created_by, "username", None), "created_on": a.created_on.isoformat()}
                                         for a in rows[:300]]})
        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        body = request.data or {}
        try:
            alias = create_alias(text=str(body.get("text") or ""), item_id=_safe_int(body.get("item_id"), 0), sion=body.get("sion") or None, user=request.user)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": alias.pk, "item_id": alias.item_id, "normalised": alias.normalized_alias}, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path=r"matching/aliases/(?P<alias_id>\d+)/deactivate", permission_classes=[])
    def matching_alias_deactivate(self, request, alias_id=None):
        if not _can_approve(request.user):
            return Response({"detail": "Requires LICENSE_MANAGER."}, status=status.HTTP_403_FORBIDDEN)
        from apps.license.services.product_intelligence.aliases import deactivate_alias
        from apps.license.services.product_matching import MatchValidationError

        try:
            deactivate_alias(alias_id=int(alias_id), user=request.user)
        except MatchValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        return Response({"id": int(alias_id), "is_active": False})

    @action(detail=False, methods=["get"], url_path="matching/resolve")
    def matching_resolve(self, request):
        """Reusable resolver (Licence Planning, Product Master, SION configuration): description + HSN + SION → candidates."""
        from apps.license.services.product_intelligence.resolver import resolve

        description = (request.query_params.get("description") or "").strip()
        if not description:
            return Response({"description": "A description is required."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resolve(description, hsn=request.query_params.get("hsn") or "", sion=request.query_params.get("sion") or None))
