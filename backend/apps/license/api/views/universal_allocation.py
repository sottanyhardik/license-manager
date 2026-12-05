from __future__ import annotations

from decimal import Decimal, DecimalException

from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import LicensePermission
from apps.license.api.serializers.universal_allocation import (
    ImportItemGroupSerializer,
    LicenceAllocationConfigurationSerializer,
    configuration_sources,
)
from apps.core.cache_utils import invalidate_item_pivot_on_commit
from apps.license.models import (
    AllocationDetail,
    AllocationRun,
    AllocationTarget,
    ImportItemGroup,
    ImportItemGroupMember,
    LicenceAllocationConfiguration,
    LicenseImportItemsModel,
    LicenseItemPlan,
)
from apps.license.services.universal_allocation_engine import (
    AllocationRequest,
    AllocationSource,
    AllocationTarget as EngineTarget,
    UniversalAllocationEngine,
    UniversalAllocationError,
)


class ImportItemGroupViewSet(viewsets.ModelViewSet):
    permission_classes = [LicensePermission]
    serializer_class = ImportItemGroupSerializer
    filterset_fields = ("license", "sion", "is_active")

    def perform_destroy(self, instance):
        if LicenceAllocationConfiguration.objects.filter(
            status=LicenceAllocationConfiguration.STATUS_PUBLISHED,
            config__source_group_id=instance.pk,
        ).exists() or instance.allocation_targets.exists():
            raise ValidationError("This group is referenced by an allocation configuration.")
        instance.delete()

    def get_queryset(self):
        return ImportItemGroup.objects.select_related("license", "sion").prefetch_related(
            Prefetch("members", queryset=ImportItemGroupMember.objects.select_related("import_item").order_by("priority", "pk"))
        )


class LicenceAllocationConfigurationViewSet(viewsets.ModelViewSet):
    permission_classes = [LicensePermission]
    serializer_class = LicenceAllocationConfigurationSerializer
    filterset_fields = ("license", "sion", "status")

    def get_queryset(self):
        return LicenceAllocationConfiguration.objects.select_related(
            "license", "sion", "published_by",
        ).prefetch_related(
            Prefetch("targets", queryset=AllocationTarget.objects.select_related("target_item", "target_group").order_by("priority", "pk")),
            "price_bands",
        )

    def perform_destroy(self, instance):
        with transaction.atomic():
            locked = LicenceAllocationConfiguration.objects.select_for_update().get(pk=instance.pk)
            if locked.status != LicenceAllocationConfiguration.STATUS_DRAFT:
                raise ValidationError("Only draft configurations can be deleted.")
            locked.delete()

    @action(detail=True, methods=("post",), url_path="publish")
    def publish(self, request, pk=None):
        configuration = self.get_object()
        serializer = self.get_serializer(configuration)
        configuration = serializer.publish(request.user)
        return Response(self.get_serializer(configuration).data)

    @action(detail=True, methods=("post",), url_path="simulate")
    def simulate(self, request, pk=None):
        configuration = self.get_object()
        try:
            source_payload = request.data.get("source") or {}
            if source_payload.get("source_import_item") is not None:
                source_item = LicenseImportItemsModel.objects.filter(
                    pk=int(source_payload["source_import_item"]), license_id=configuration.license_id,
                ).first()
                if not source_item:
                    raise ValidationError("Source import item does not belong to this licence.")
                source, _group_id = self._source_for_item(configuration, source_item, source_payload)
            else:
                source = self._source(source_payload)
            targets = self._targets(configuration, source)
            result = self._execute(configuration, source, targets)
        except (UniversalAllocationError, DecimalException, ValueError, TypeError, KeyError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(self._result_payload(configuration, result, is_simulation=True))

    @action(detail=True, methods=("post",), url_path="commit-run")
    def commit_run(self, request, pk=None):
        configuration = self.get_object()
        if configuration.status != LicenceAllocationConfiguration.STATUS_PUBLISHED:
            return Response({"detail": "Only published allocation configurations can create committed runs."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            source_payload = request.data.get("source") or {}
            source_import_item_id = int(source_payload["source_import_item"])
            with transaction.atomic():
                source_item = LicenseImportItemsModel.objects.select_for_update().get(pk=source_import_item_id, license_id=configuration.license_id)
                existing = self._committed_run(configuration, source_item)
                if existing:
                    for field, persisted in existing.input_snapshot.items():
                        if field in source_payload and field not in {"source_import_item", "source_id"}:
                            candidate = source_payload[field]
                            if field not in {"unit", "currency"} and candidate is not None and persisted is not None:
                                candidate, persisted = Decimal(str(candidate)), Decimal(str(persisted))
                            if candidate != persisted:
                                raise ValidationError("A committed run is immutable. Create a new configuration for changed inputs.")
                    return Response(self._committed_payload(existing), status=status.HTTP_201_CREATED)
                if LicenseItemPlan.objects.filter(
                    import_item=source_item, is_active=True, is_deleted=False, is_cancelled=False,
                ).exists():
                    raise ValidationError("This import item already has active plan lines.")
                source, group_id = self._source_for_item(configuration, source_item, source_payload)
                targets = self._targets(configuration, source)
                result = self._execute(configuration, source, targets)
                run = self._save_committed_run(configuration, source_item, source, result, group_id)
                invalidate_item_pivot_on_commit()

        except LicenseImportItemsModel.DoesNotExist:
            return Response({"detail": "Source import item does not belong to this licence."}, status=status.HTTP_400_BAD_REQUEST)
        except (UniversalAllocationError, DecimalException, ValueError, TypeError, KeyError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payload = self._result_payload(configuration, result, is_simulation=False)
        payload["run"] = run.pk
        payload["run_uid"] = str(run.uid)
        return Response(payload, status=status.HTTP_201_CREATED)

    def _execute(self, configuration, source, targets):
        return UniversalAllocationEngine().allocate(AllocationRequest(
            source=source,
            targets=targets,
            percentage_basis=configuration.percentage_basis,
            allocation_method=configuration.allocation_method,
            shortfall_behaviour=configuration.shortfall_behaviour,
        ))

    def _source_for_item(self, configuration, source_item, overrides):
        allowed, group_id = configuration_sources(configuration)
        if (
            configuration.sion_id and source_item.confirmed_norm_parent_id
            and source_item.confirmed_norm_parent.norm_id != configuration.sion_id
        ):
            raise ValidationError("Source import item is confirmed for a different SION norm.")
        if allowed and source_item.pk not in allowed:
            raise ValidationError("Select a source included in the allocation configuration.")
        source = self._source({
            "quantity": source_item.quantity,
            "cif": source_item.cif_fc,
            "unit": source_item.unit,
            "currency": "USD",
            "eligible_quantity": source_item.quantity,
            "available_quantity": max(source_item.available_quantity or 0, 0),
            "eligible_cif": source_item.cif_fc,
            "available_cif": max(source_item.available_value or 0, 0),
            **overrides,
            "source_id": str(source_item.pk),
        })
        if source.quantity > source_item.quantity or source.cif > source_item.cif_fc:
            raise ValidationError("Run inputs exceed the original import item's quantity or CIF.")
        return source, group_id

    def _source(self, data):
        return AllocationSource(
            source_id=str(data.get("source_id") or "simulation-source"),
            quantity=Decimal(str(data["quantity"])),
            cif=Decimal(str(data["cif"])),
            unit=str(data.get("unit") or "kg"),
            currency=str(data.get("currency") or "usd"),
            eligible_quantity=Decimal(str(data["eligible_quantity"])) if data.get("eligible_quantity") is not None else None,
            available_quantity=Decimal(str(data["available_quantity"])) if data.get("available_quantity") is not None else None,
            eligible_cif=Decimal(str(data["eligible_cif"])) if data.get("eligible_cif") is not None else None,
            available_cif=Decimal(str(data["available_cif"])) if data.get("available_cif") is not None else None,
            configured_value_basis=Decimal(str(data["configured_value_basis"])) if data.get("configured_value_basis") is not None else None,
        )

    def _targets(self, configuration, source):
        observed_rate = source.cif / source.quantity if source.quantity else None
        band = next((
            row for row in configuration.price_bands.all()
            if observed_rate is not None
            and (row.minimum is None or observed_rate > row.minimum or (row.include_minimum and observed_rate == row.minimum))
            and (row.maximum is None or observed_rate < row.maximum or (row.include_maximum and observed_rate == row.maximum))
        ), None)
        rows = configuration.targets.filter(is_active=True).order_by("priority", "pk")
        return [
            EngineTarget(
                target_id=str(row.target_item_id or row.target_group_id or row.name),
                percentage=Decimal(str(row.percentage or 0)),
                priority=row.priority,
                unit_price=row.unit_price if row.unit_price is not None else band.target_rate if band else None,
                min_rate=row.min_rate,
                max_rate=min((rate for rate in (row.max_rate, band.max_rate if band else None) if rate is not None), default=None),
                quantity_capacity=row.quantity_capacity,
                cif_capacity=row.cif_capacity,
                metadata={
                    "target_row_id": row.pk,
                    "target_item_id": row.target_item_id,
                    "target_group_id": row.target_group_id,
                    "name": row.name,
                    "price_band_name": band.name if band else None,
                    "observed_source_rate": str(observed_rate) if observed_rate is not None else None,
                },
            )
            for row in rows
        ]

    def _result_payload(self, configuration, result, *, is_simulation):
        return {
            "configuration": configuration.pk,
            "configuration_version": configuration.version,
            "is_simulation": is_simulation,
            "details": [
                {
                    "source_id": row.source_id,
                    "target_id": row.target_id,
                    "quantity": str(row.quantity),
                    "cif": str(row.cif),
                    "actual_rate": str(row.actual_rate),
                    "priority": row.priority,
                    "metadata": row.metadata,
                }
                for row in result.details
            ],
            "unallocated_quantity": str(result.unallocated_quantity),
            "unallocated_cif": str(result.unallocated_cif),
            "reconciliation": {
                "source_quantity": str(result.reconciliation.source_quantity),
                "allocated_quantity": str(result.reconciliation.allocated_quantity),
                "unallocated_quantity": str(result.reconciliation.unallocated_quantity),
                "quantity_difference": str(result.reconciliation.quantity_difference),
                "source_cif": str(result.reconciliation.source_cif),
                "allocated_cif": str(result.reconciliation.allocated_cif),
                "unallocated_cif": str(result.reconciliation.unallocated_cif),
                "cif_difference": str(result.reconciliation.cif_difference),
            },
            "warnings": result.warnings,
        }

    def _configuration_snapshot(self, configuration):
        serializer = self.get_serializer(configuration)
        return serializer.data

    def _committed_run(self, configuration, source_item):
        return AllocationRun.objects.filter(
            configuration=configuration,
            configuration_version=configuration.version,
            license=configuration.license,
            is_simulation=False,
            status="COMPLETED",
            input_snapshot__source_import_item=source_item.pk,
        ).first()

    def _committed_payload(self, run):
        summary = run.result_summary
        return {
            "configuration": run.configuration_id,
            "configuration_version": run.configuration_version,
            "run": run.pk,
            "run_uid": str(run.uid),
            "is_simulation": False,
            "details": [
                {
                    "source_id": str(row.source_import_item_id),
                    "target_id": str(row.target_item_id),
                    "quantity": str(row.quantity),
                    "cif": str(row.cif),
                    "actual_rate": str(row.actual_rate),
                    "priority": row.target.priority if row.target_id else None,
                    "metadata": row.metadata,
                }
                for row in run.details.select_related("target").order_by("target__priority", "target_item_id")
            ],
            "unallocated_quantity": summary["unallocated_quantity"],
            "unallocated_cif": summary["unallocated_cif"],
            "reconciliation": {
                "source_quantity": run.input_snapshot["quantity"],
                "source_cif": run.input_snapshot["cif"],
                **{key: value for key, value in summary.items() if key != "warnings"},
            },
            "warnings": summary["warnings"],
        }

    def _save_committed_run(self, configuration, source_item, source, result, group_id):
        now = timezone.now()
        input_snapshot = {
            "source_import_item": source_item.pk,
            "source_id": source.source_id,
            "quantity": str(source.quantity),
            "cif": str(source.cif),
            "unit": source.unit,
            "currency": source.currency,
            "eligible_quantity": str(source.eligible_quantity) if source.eligible_quantity is not None else None,
            "available_quantity": str(source.available_quantity) if source.available_quantity is not None else None,
            "eligible_cif": str(source.eligible_cif) if source.eligible_cif is not None else None,
            "available_cif": str(source.available_cif) if source.available_cif is not None else None,
            "configured_value_basis": str(source.configured_value_basis) if source.configured_value_basis is not None else None,
        }
        run = AllocationRun(
            configuration=configuration,
            license=configuration.license,
            sion=configuration.sion,
            configuration_version=configuration.version,
            status="COMPLETED",
            is_simulation=False,
            started_at=now,
            completed_at=now,
            input_snapshot=input_snapshot,
            configuration_snapshot=self._configuration_snapshot(configuration),
            result_summary=self._result_summary(result),
        )
        run.full_clean()
        run.save()
        target_rows = {str(row.pk): row for row in configuration.targets.all()}
        for detail in result.details:
            target_row_id = detail.metadata.get("target_row_id")
            target = target_rows.get(str(target_row_id)) if target_row_id is not None else None
            row = AllocationDetail(
                run=run,
                source_import_item=source_item,
                source_group_id=group_id,
                target=target,
                target_item=target.target_item if target else None,
                rule_reference=str(configuration.uid),
                quantity=detail.quantity,
                cif=detail.cif,
                actual_rate=detail.actual_rate,
                unallocated_quantity=result.unallocated_quantity,
                unallocated_cif=result.unallocated_cif,
                source_transaction=f"allocation-run:{run.uid}:source:{source_item.pk}",
                metadata=detail.metadata,
            )
            row.full_clean()
            row.save()
            self._upsert_plan_line_from_detail(row)
        return run

    def _upsert_plan_line_from_detail(self, detail):
        if detail.target_item_id is None:
            return None
        provenance = {
            "strategy": "UNIVERSAL_ALLOCATION",
            "allocation_run_id": detail.run_id,
            "allocation_run_uid": str(detail.run.uid),
            "allocation_detail_id": detail.pk,
            "allocation_configuration_id": detail.run.configuration_id,
            "allocation_configuration_uid": str(detail.run.configuration.uid),
            "allocation_configuration_version": detail.run.configuration_version,
            "source_item_ids": [detail.source_import_item_id],
            "source_group_id": detail.source_group_id,
            "sion_id": detail.run.sion_id,
            "sion_code": detail.run.sion.norm_class if detail.run.sion_id else None,
            "target_item_id": detail.target_item_id,
            "rule_reference": detail.rule_reference,
        }
        unit_price = (detail.cif / detail.quantity).quantize(Decimal("0.01")) if detail.quantity else Decimal("0.00")
        plan = LicenseItemPlan.objects.filter(
            import_item=detail.source_import_item,
            item_name=detail.target_item,
            allocation_provenance__allocation_detail_id=detail.pk,
        ).first()
        if plan is None:
            plan = LicenseItemPlan(import_item=detail.source_import_item, item_name=detail.target_item)
        plan.license = detail.source_import_item.license
        plan.planned_quantity = detail.quantity
        plan.remaining_quantity = detail.quantity
        plan.planned_cif_fc = detail.cif
        plan.remaining_cif_fc = detail.cif
        plan.unit_price = unit_price
        plan.allocation_provenance = provenance
        plan.is_active = True
        plan.is_deleted = False
        plan.is_cancelled = False
        plan.full_clean()
        plan.save()
        detail.metadata = {**(detail.metadata or {}), "license_item_plan_id": plan.pk}
        detail.save(update_fields=["metadata", "modified_on"])
        return plan

    def _result_summary(self, result):
        return {
            "allocated_quantity": str(result.reconciliation.allocated_quantity),
            "allocated_cif": str(result.reconciliation.allocated_cif),
            "unallocated_quantity": str(result.unallocated_quantity),
            "unallocated_cif": str(result.unallocated_cif),
            "quantity_difference": str(result.reconciliation.quantity_difference),
            "cif_difference": str(result.reconciliation.cif_difference),
            "warnings": result.warnings,
        }
