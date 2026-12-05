import hashlib
import json
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import LicensePermission
from apps.license.api.serializers.planning_group import PlanningGroupSerializer, PlanningGroupVersionSerializer
from apps.license.models import LicenseImportItemsModel, PlanningGroup, PlanningGroupConfirmation
from apps.license.services.planning_group_optimizer import PlanningGroupOptimizer


def _stable_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _sha256(value):
    return hashlib.sha256(_stable_json(value).encode("utf-8")).hexdigest()


def _preview_material(group, result):
    allocations = []
    for allocation in result.allocations:
        provenance = dict(result.provenance_by_key.get(allocation.key, {}))
        provenance.pop("calculated_at", None)
        allocations.append({
            "key": allocation.key,
            "canonical_item_name": allocation.canonical_item_name,
            "sion_norm": allocation.sion_norm,
            "max_quantity": str(allocation.max_quantity),
            "rate": str(allocation.rate),
            "quantity": str(allocation.quantity),
            "cif": str(allocation.cif),
            "status": allocation.status,
            "reason": allocation.reason,
            "provenance": provenance,
        })
    return {
        "planning_group": group.pk,
        "planning_mode": group.planning_mode,
        "group_modified_on": group.modified_on.isoformat() if group.modified_on else None,
        "utilized_quantity": str(result.utilized_quantity),
        "utilized_cif": str(result.utilized_cif),
        "remaining_quantity": str(result.remaining_quantity),
        "remaining_cif": str(result.remaining_cif),
        "is_feasible": result.is_feasible,
        "residual_explanation": result.residual_explanation,
        "allocations": allocations,
    }


def _preview_payload(group, result):
    material = _preview_material(group, result)
    payload = {
        "planning_group": group.pk,
        "planning_mode": group.planning_mode,
        "utilized_quantity": str(result.utilized_quantity),
        "utilized_cif": str(result.utilized_cif),
        "remaining_quantity": str(result.remaining_quantity),
        "remaining_cif": str(result.remaining_cif),
        "is_feasible": result.is_feasible,
        "residual_explanation": result.residual_explanation,
        "input_fingerprint": _sha256(material),
        "allocations": [
            {
                "key": allocation.key,
                "canonical_item_name": allocation.canonical_item_name,
                "sion_norm": allocation.sion_norm,
                "quantity": str(allocation.quantity),
                "cif": str(allocation.cif),
                "rate": str(allocation.rate),
                "status": allocation.status,
                "reason": allocation.reason,
                "provenance": result.provenance_by_key.get(allocation.key, {}),
            }
            for allocation in result.allocations
        ],
    }
    return payload


class PlanningGroupViewSet(viewsets.ModelViewSet):
    serializer_class = PlanningGroupSerializer
    permission_classes = [LicensePermission]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["is_active", "planning_mode", "owner_approved"]
    search_fields = ["name", "items__canonical_item__name"]

    def get_queryset(self):
        queryset = PlanningGroup.objects.prefetch_related("items__canonical_item", "versions").order_by("priority", "name", "pk")
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(items__is_active=True, items__canonical_item__name__icontains=search)
            ).distinct()
        return queryset

    def destroy(self, request, *args, **kwargs):
        return Response({"detail": "Planning groups are deactivated through update so audit history is preserved."}, status=status.HTTP_405_METHOD_NOT_ALLOWED)

    @action(detail=True, methods=["get"], url_path="versions")
    def versions(self, request, pk=None):
        group = self.get_object()
        page = self.paginate_queryset(group.versions.all())
        rows = page if page is not None else group.versions.all()
        serializer = PlanningGroupVersionSerializer(rows, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="preview")
    def preview(self, request, pk=None):
        group = self.get_object()
        try:
            total_quantity = Decimal(str(request.data.get("total_quantity", "0")))
            total_cif = Decimal(str(request.data.get("total_cif", "0")))
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "total_quantity and total_cif must be valid decimals."}, status=status.HTTP_400_BAD_REQUEST)

        if total_quantity <= Decimal("0.000") or total_cif <= Decimal("0.00"):
            return Response({"detail": "total_quantity and total_cif must be positive."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = PlanningGroupOptimizer.preview_live(
                group=group, total_quantity=total_quantity, total_cif=total_cif
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_preview_payload(group, result))


    @action(detail=True, methods=["post"], url_path="confirm")
    @transaction.atomic
    def confirm(self, request, pk=None):
        group = self.get_object()
        try:
            total_quantity = Decimal(str(request.data.get("total_quantity", "0")))
            total_cif = Decimal(str(request.data.get("total_cif", "0")))
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "total_quantity and total_cif must be valid decimals."}, status=status.HTTP_400_BAD_REQUEST)

        if total_quantity <= Decimal("0.000") or total_cif <= Decimal("0.00"):
            return Response({"detail": "total_quantity and total_cif must be positive."}, status=status.HTTP_400_BAD_REQUEST)
        supplied_preview_fingerprint = str(request.data.get("preview_fingerprint") or "")
        if not supplied_preview_fingerprint:
            return Response({
                "code": "PREVIEW_FINGERPRINT_REQUIRED",
                "detail": "Confirm a current preview by sending its input_fingerprint as preview_fingerprint.",
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            result = PlanningGroupOptimizer.preview_live(
                group=group, total_quantity=total_quantity, total_cif=total_cif
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        preview_payload = _preview_payload(group, result)
        current_fingerprint = preview_payload["input_fingerprint"]
        if supplied_preview_fingerprint != current_fingerprint:
            return Response({
                "code": "STALE_PREVIEW",
                "detail": "The preview inputs changed before confirmation. Generate a fresh preview.",
                "expected_preview_fingerprint": supplied_preview_fingerprint,
                "current": {
                    "input_fingerprint": current_fingerprint,
                    "utilized_quantity": preview_payload["utilized_quantity"],
                    "utilized_cif": preview_payload["utilized_cif"],
                    "remaining_quantity": preview_payload["remaining_quantity"],
                    "remaining_cif": preview_payload["remaining_cif"],
                },
            }, status=status.HTTP_409_CONFLICT)

        request_material = {
            "planning_group": group.pk,
            "total_quantity": str(total_quantity),
            "total_cif": str(total_cif),
            "preview_fingerprint": supplied_preview_fingerprint,
        }
        request_fingerprint = _sha256(request_material)
        idempotency_key = str(request.data.get("idempotency_key") or f"auto:{request_fingerprint}")[:128]

        try:
            with transaction.atomic():
                confirmation = PlanningGroupConfirmation.objects.create(
                    group=group,
                    idempotency_key=idempotency_key,
                    request_fingerprint=request_fingerprint,
                    preview_fingerprint=supplied_preview_fingerprint or current_fingerprint,
                    response_payload={},
                    plan_line_ids=[],
                )
        except IntegrityError:
            confirmation = PlanningGroupConfirmation.objects.select_for_update().get(
                group=group, idempotency_key=idempotency_key
            )
            if confirmation.request_fingerprint != request_fingerprint:
                return Response({
                    "code": "IDEMPOTENCY_KEY_CONFLICT",
                    "detail": "The idempotency key was already used with a different confirmation request.",
                }, status=status.HTTP_409_CONFLICT)
            return Response(confirmation.response_payload, status=status.HTTP_200_OK)

        import_item_ids = [
            result.provenance_by_key.get(allocation.key, {}).get("import_item_id")
            for allocation in result.allocations
            if allocation.status == "allocated" and allocation.quantity > Decimal("0.000")
        ]
        import_item_ids = sorted({item_id for item_id in import_item_ids if item_id is not None})
        locked_items = {
            row.pk: row
            for row in LicenseImportItemsModel.objects.select_for_update().filter(pk__in=import_item_ids).select_related("license").order_by("pk")
        }
        plan_lines = []
        for allocation in result.allocations:
            if allocation.status != "allocated" or allocation.quantity <= Decimal("0.000"):
                continue
            provenance = dict(result.provenance_by_key.get(allocation.key, {}))
            provenance["input_fingerprint"] = current_fingerprint
            provenance["request_fingerprint"] = request_fingerprint
            provenance["idempotency_key"] = idempotency_key
            import_item = locked_items.get(provenance.get("import_item_id"))
            if import_item is None:
                return Response({"detail": "Live entitlement changed before confirmation."}, status=status.HTTP_409_CONFLICT)
            membership = group.items.select_related("canonical_item").get(pk=provenance["planning_group_item"])
            plan = PlanningGroupOptimizer.create_plan_line_from_allocation(
                license=import_item.license,
                import_item=import_item,
                allocation_key=allocation.key,
                item_name=membership.canonical_item,
                allocation_quantity=allocation.quantity,
                allocation_cif=allocation.cif,
                planning_group=group,
                planning_group_item=membership,
                provenance=provenance,
            )
            plan_lines.append({
                "id": plan.pk,
                "import_item": import_item.pk,
                "item_name": membership.canonical_item_id,
                "item_name_display": membership.canonical_item.name,
                "planned_quantity": str(plan.planned_quantity),
                "planned_cif_fc": str(plan.planned_cif_fc),
                "unit_price": str(plan.unit_price),
                "planning_group_item": membership.pk,
            })

        response_payload = {
            "planning_group": group.pk,
            "planning_mode": group.planning_mode,
            "input_fingerprint": current_fingerprint,
            "request_fingerprint": request_fingerprint,
            "idempotency_key": idempotency_key,
            "plan_lines": plan_lines,
            "utilized_quantity": str(result.utilized_quantity),
            "utilized_cif": str(result.utilized_cif),
            "remaining_quantity": str(result.remaining_quantity),
            "remaining_cif": str(result.remaining_cif),
            "residual_explanation": result.residual_explanation,
        }
        confirmation.response_payload = response_payload
        confirmation.plan_line_ids = [row["id"] for row in plan_lines]
        confirmation.save(update_fields=["response_payload", "plan_line_ids", "modified_on"])
        return Response(response_payload, status=status.HTTP_201_CREATED)

