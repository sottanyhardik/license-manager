"""CRUD + test endpoint for the editable Item Pivot classification rules."""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import LicensePermission
from apps.license.models import PivotCategoryRule, PivotNormColumns
from apps.license.services import pivot_rule_engine as engine
from apps.license.services.pivot_column_preview import preview_columns
from apps.license.services.pivot_rule_preview import StaleOrder, preview_change
from apps.license.services.product_classification import classify_product

logger = logging.getLogger(__name__)

# What the rule editor may offer. Keys are the engine's leaf ops.
CONDITION_OPS = [
    {"op": "hsn_prefix", "label": "HSN starts with", "hint": "e.g. 1513"},
    {"op": "hsn_equals", "label": "HSN equals", "hint": "full code"},
    {"op": "text_any", "label": "Description contains (any)", "hint": "numbers match only where a code starts"},
    {"op": "text_word", "label": "Description has whole word (any)", "hint": "e.g. PP"},
    {"op": "phrase_any", "label": "Description phrase (any)", "hint": "punctuation ignored, lower-case"},
    {"op": "phrase_word", "label": "Description phrase whole word (any)", "hint": "punctuation ignored"},
    {"op": "phrase_regex", "label": "Description regex (punctuation ignored)", "hint": "lower-case text"},
    {"op": "name_regex", "label": "Product-name regex (whole words)", "hint": "UPPER-CASE text; C969 style"},
    {"op": "name_regex_start", "label": "Product-name regex (word start)", "hint": "UPPER-CASE text"},
    {"op": "name_equals", "label": "Description equals", "hint": "UPPER-CASE; '' = blank"},
    {"op": "norm_equals", "label": "SION norm is", "hint": "e.g. E1"},
    {"op": "always", "label": "Always", "hint": "catch-all"},
]


class PivotCategoryRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PivotCategoryRule
        fields = (
            "id", "norm_scope", "stage", "priority", "category", "outcome", "resolution", "condition",
            "key", "reason", "multi_signals", "sort_order", "is_active", "created_on", "modified_on",
        )
        read_only_fields = ("created_on", "modified_on")
        extra_kwargs = {"category": {"allow_blank": True, "required": False}}  # ambiguous rules have none

    def validate_norm_scope(self, value):
        return (value or "").strip().upper()

    def validate_category(self, value):
        return " ".join((value or "").split()).upper()

    def validate_condition(self, value):
        try:
            engine.validate_condition(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        return value

    def validate_multi_signals(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Must be a list of conditions.")
        for condition in value:
            self.validate_condition(condition)
        return value

    def validate(self, attrs):
        outcome = attrs.get("outcome", getattr(self.instance, "outcome", PivotCategoryRule.CONFIRMED))
        category = attrs.get("category", getattr(self.instance, "category", ""))
        if outcome == PivotCategoryRule.CONFIRMED and not category:
            raise serializers.ValidationError({"category": "A category is required unless the rule is ambiguous."})
        return attrs


class PivotCategoryRuleViewSet(viewsets.ModelViewSet):
    """Rules that decide which Item Pivot column a licence line lands in. Saving one re-maps the
    pivot on its next load (the report cache key includes the rules' fingerprint)."""
    permission_classes = [LicensePermission]
    serializer_class = PivotCategoryRuleSerializer
    pagination_class = None  # a few dozen rows; the editor needs them all
    filterset_fields = ("norm_scope", "is_active")
    queryset = PivotCategoryRule.objects.all()

    def _audit(self, action, event, rule_id, before=None, after=None):
        from apps.core.models import ActivityLog
        u = self.request.user
        try:  # audit failure must never fail the request
            ActivityLog.objects.create(
                user=u, username=u.username or "", action=action, module="PIVOT_RULE",
                resource_id=str(rule_id or ""), description=event, endpoint=self.request.path,
                method=self.request.method, status_code=200,
                extra={"event": event, "rule_id": rule_id, "before": before, "after": after})
        except Exception:
            logger.exception("Unable to persist pivot rule audit event %s", event)

    def perform_create(self, serializer):
        rule = serializer.save(created_by=self.request.user, modified_by=self.request.user)
        self._audit("CREATE", "RULE_CREATED", rule.pk, after=rule.condition)

    def perform_update(self, serializer):
        before = serializer.instance.condition
        rule = serializer.save(modified_by=self.request.user)
        self._audit("UPDATE", "RULE_UPDATED", rule.pk, before=before, after=rule.condition)

    def perform_destroy(self, instance):
        rule_id, before = instance.pk, instance.condition
        instance.delete()
        self._audit("DELETE", "RULE_DELETED", rule_id, before=before)

    @action(detail=False, methods=("post",))
    def preview(self, request):
        """Which DFIAs would change pivot column if this change were saved. Nothing is written.

        Body is one of ``{"rule": {...fields}, "id": <existing id, optional>}`` (create, edit, or
        switch on/off), ``{"delete_id": <id>}`` or ``{"reorder": {"norm_scope", "stage", "ids"}}``."""
        data = request.data
        if isinstance(data.get("reorder"), dict):
            body = data["reorder"]
            try:
                stage, ids = int(body.get("stage", 0)), [int(i) for i in body.get("ids") or []]
            except (TypeError, ValueError):
                return Response({"ids": "Rule ids and stage must be whole numbers."}, status=400)
            try:
                return Response(preview_change(reorder=(str(body.get("norm_scope") or "").strip().upper(), stage, ids)))
            except StaleOrder as exc:
                return Response({"ids": str(exc)}, status=409)
        if data.get("delete_id") is not None:
            try:
                delete_id = int(data["delete_id"])
            except (TypeError, ValueError):
                return Response({"delete_id": "Must be a rule id."}, status=400)
            if not PivotCategoryRule.objects.filter(pk=delete_id).exists():
                return Response({"delete_id": "Rule not found."}, status=404)
            return Response(preview_change(delete_id=delete_id))
        if not isinstance(data.get("rule"), dict):
            return Response({"rule": "Send the proposed rule, or delete_id."}, status=400)
        instance = None
        if data.get("id") is not None:
            instance = PivotCategoryRule.objects.filter(pk=data["id"]).first()
            if instance is None:
                return Response({"id": "Rule not found."}, status=404)
        serializer = self.get_serializer(instance, data=data["rule"], partial=instance is not None)
        serializer.is_valid(raise_exception=True)
        proposed = PivotCategoryRule(**{**(self._fields(instance) if instance else {}), **serializer.validated_data})
        proposed.pk = instance.pk if instance else None
        return Response(preview_change(upsert=proposed))

    @staticmethod
    def _fields(rule):
        return {f.name: getattr(rule, f.name) for f in PivotCategoryRule._meta.concrete_fields
                if f.name not in {"id", "created_on", "created_by", "modified_on", "modified_by"}}

    @staticmethod
    def _replan_moved_licences(licence_ids):
        """Queue a re-plan for each planned licence whose lines changed pivot column (coalesced; runs off-request)."""
        from apps.license.models import LicenseItemPlan
        from apps.license.services.replan_requests import mark_license_replan_source_changed

        planned = LicenseItemPlan.objects.filter(license_id__in=licence_ids, is_active=True, is_deleted=False,
                                                 is_cancelled=False).values_list("license_id", flat=True).distinct()
        for licence_id in planned:
            try:
                mark_license_replan_source_changed(license_id=licence_id, reason="pivot_rule_reordered",
                                                   source_model="license.PivotCategoryRule")
            except Exception:  # the order is already saved; a failed queue must not fail the request
                logger.exception("Could not queue the re-plan of licence %s after a pivot rule reorder", licence_id)

    @action(detail=False, methods=("post",))
    def reorder(self, request):
        """Renumber one scope+stage in the given order (10, 20, 30...). ``ids`` must be exactly that
        group's rules, active or not, so a stale drag cannot silently drop or duplicate a rule."""
        scope = str(request.data.get("norm_scope") or "").strip().upper()
        try:
            stage, ids = int(request.data.get("stage", 0)), [int(i) for i in request.data.get("ids") or []]
        except (TypeError, ValueError):
            return Response({"ids": "Rule ids and stage must be whole numbers."}, status=400)
        # Which licences would change pivot column; computed before the write, re-planned after it commits.
        try:
            moved_ids = preview_change(reorder=(scope, stage, ids))["moved_licence_ids"]
        except StaleOrder:
            return Response({"ids": "The list changed. Reload the rules and try again."}, status=409)
        with transaction.atomic():
            rules = {r.id: r for r in PivotCategoryRule.objects.select_for_update().filter(norm_scope=scope, stage=stage)}
            if len(ids) != len(set(ids)) or set(ids) != set(rules):
                return Response({"ids": "The list changed. Reload the rules and try again."}, status=409)
            before_ids = sorted(rules, key=lambda i: (rules[i].priority, i))
            now = timezone.now()
            for position, rule_id in enumerate(ids, start=1):
                rule = rules[rule_id]
                rule.priority, rule.modified_by, rule.modified_on = position * 10, request.user, now
            # bulk_update skips save()/signals; modified_on feeds the report-cache fingerprint, so set it above.
            PivotCategoryRule.objects.bulk_update(rules.values(), ["priority", "modified_by", "modified_on"])
        engine.clear_cache()
        self._audit("UPDATE", "RULES_REORDERED", None, before={"ids": before_ids},
                    after={"norm_scope": scope, "stage": stage, "ids": ids})
        self._replan_moved_licences(moved_ids)
        return Response(self.get_serializer(PivotCategoryRule.objects.filter(norm_scope=scope, stage=stage), many=True).data)

    @action(detail=False, methods=("get",))
    def meta(self, request):
        scopes = sorted(set(PivotCategoryRule.objects.values_list("norm_scope", flat=True)))
        return Response({
            "condition_ops": CONDITION_OPS,
            "operators": ["AND", "OR", "NOT"],
            "outcomes": [{"value": v, "label": l} for v, l in PivotCategoryRule._meta.get_field("outcome").choices],
            "resolutions": [{"value": v, "label": l} for v, l in PivotCategoryRule._meta.get_field("resolution").choices],
            "norm_scopes": scopes,
            "fingerprint": engine.rules_fingerprint(),
        })

    @action(detail=False, methods=("post",))
    def test(self, request):
        """Dry run: which category (and which rule) a line gets under the saved rules."""
        data = request.data
        hs_code, description = str(data.get("hs_code") or ""), str(data.get("description") or "")
        norm = str(data.get("norm") or "").strip().upper()
        steps = []
        if norm and engine.has_rules_for(norm):
            steps.append((norm, engine.classify_scope(norm, hs_code, description)))
        steps.append(("", engine.classify_scope("", hs_code, description, norm)))
        decided = next(((s, m) for s, m in steps if m.status != engine.UNMATCHED), (None, engine.NO_MATCH))
        return Response({
            "category": classify_product(hs_code, description, norm),  # includes the norm guards
            "scope": decided[0],
            "rule_key": decided[1].rule_key,
            "status": decided[1].status,
            "reason": decided[1].reason,
            "multi_product": decided[1].multi_product,
        })


class PivotNormColumnsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PivotNormColumns
        fields = ("id", "norm_scope", "position", "categories", "modified_on")
        read_only_fields = ("modified_on",)

    def validate_norm_scope(self, value):
        value = (value or "").strip().upper()
        if not value:
            raise serializers.ValidationError("A SION norm is required.")
        return value

    def validate_categories(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Must be a list of column names.")
        names = [" ".join(str(v).split()).upper() for v in value]
        if any(not n for n in names):
            raise serializers.ValidationError("Column names cannot be blank.")
        if len(set(names)) != len(names):
            raise serializers.ValidationError("A column can only be listed once.")
        return names


class PivotNormColumnsViewSet(viewsets.ModelViewSet):
    """Display order of the Item Pivot columns, one row per SION norm. Display only: it never changes
    which column a line is classified into."""
    permission_classes = [LicensePermission]
    serializer_class = PivotNormColumnsSerializer
    pagination_class = None
    queryset = PivotNormColumns.objects.all()

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, modified_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(modified_by=self.request.user)

    @action(detail=False, methods=("get",))
    def effective(self, request):
        """One norm's columns in the order the pivot shows them, each with the planning rule that places it
        (``source`` = planning_rule) or none (``stored_column``: ordered here, below the planning outputs)."""
        norm = str(request.query_params.get("norm") or "").strip().upper()
        if not norm:
            return Response({"norm": "Pass ?norm=<SION norm>."}, status=400)
        return Response({"norm": norm, "columns": engine.effective_column_order(norm)})

    @action(detail=False, methods=("post",))
    def preview(self, request):
        """How the pivot's columns would be laid out if this change were saved. Nothing is written.

        Body: ``{"columns": {...fields}, "id": <existing id, optional>}`` (a norm's column list, or a new norm)
        or ``{"positions": {"<id>": <block position>, ...}}`` (moving norm blocks)."""
        data = request.data
        if isinstance(data.get("positions"), dict):
            try:
                positions = {int(k): int(v) for k, v in data["positions"].items()}
            except (TypeError, ValueError):
                return Response({"positions": "Must map row ids to whole-number positions."}, status=400)
            if not set(positions) <= set(PivotNormColumns.objects.filter(pk__in=positions).values_list("pk", flat=True)):
                return Response({"positions": "Unknown column-order row."}, status=404)
            return Response(preview_columns(positions=positions))
        if not isinstance(data.get("columns"), dict):
            return Response({"columns": "Send the proposed column order, or positions."}, status=400)
        instance = None
        if data.get("id") is not None:
            instance = PivotNormColumns.objects.filter(pk=data["id"]).first()
            if instance is None:
                return Response({"id": "Column order not found."}, status=404)
        serializer = self.get_serializer(instance, data=data["columns"], partial=instance is not None)
        serializer.is_valid(raise_exception=True)
        base = {"norm_scope": instance.norm_scope, "position": instance.position, "categories": instance.categories} if instance else {"position": 100}
        proposed = PivotNormColumns(**{**base, **serializer.validated_data})
        proposed.pk = instance.pk if instance else None
        return Response(preview_columns(upsert=proposed))
