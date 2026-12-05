"""Adapter from persisted PlanningGroup configuration to pure optimizers.

This layer is intentionally thin. It translates owner-configured group members
and externally validated entitlement rows into calculation inputs, then attaches
provenance needed by later plan, allotment, BOE, pivot and export integration.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping, Any

from django.db import transaction

from apps.core.models import ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, PlanningGroup, PlanningGroupItem
from apps.license.services.planning_entitlement import PlanningEntitlementService
from apps.license.services.split_planning_optimizer import (
    SplitInput,
    ValueOptimizationAllocation,
    ValueOptimizationInput,
    ValueOptimizationResult,
    optimize_split_plan,
    optimize_value_plan,
)


@dataclass(frozen=True)
class PlanningGroupPreviewResult:
    calculation: ValueOptimizationResult
    provenance_by_key: dict[str, dict[str, Any]]

    def __getattr__(self, name):
        return getattr(self.calculation, name)


class PlanningGroupOptimizer:
    """Build optimizer inputs from persisted planning-group configuration."""

    @classmethod
    def preview_value_optimization(
        cls,
        *,
        group: PlanningGroup,
        total_quantity: Decimal,
        total_cif: Decimal,
        entitlements: Mapping[int, Mapping[str, Any]],
    ) -> PlanningGroupPreviewResult:
        if group.planning_mode != PlanningGroup.VALUE_OPTIMIZATION:
            raise ValueError("Planning group is not configured for VALUE_OPTIMIZATION.")

        products: list[ValueOptimizationInput] = []
        provenance_by_key: dict[str, dict[str, Any]] = {}
        memberships = group.items.filter(is_active=True).select_related("canonical_item").order_by("priority", "canonical_item__name", "pk")
        for membership in memberships:
            entitlement = entitlements.get(membership.canonical_item_id)
            if entitlement is None:
                key = f"planning-group-item:{membership.pk}"
                products.append(cls._blocked_input(membership, key, "No eligible entitlement was supplied for this canonical item."))
                provenance_by_key[key] = cls._provenance(group, membership, key)
                continue

            key = str(entitlement.get("key") or f"planning-group-item:{membership.pk}")
            rate = cls._member_rate(membership, group)
            products.append(
                ValueOptimizationInput(
                    key=key,
                    canonical_item_name=membership.canonical_item.name,
                    sion_norm=str(entitlement.get("sion_norm") or ""),
                    max_quantity=Decimal(str(entitlement.get("max_quantity", "0"))),
                    rate=rate,
                    priority=membership.priority,
                    is_eligible=bool(entitlement.get("is_eligible", True)),
                    ineligibility_reason=str(entitlement.get("ineligibility_reason") or ""),
                )
            )
            provenance = cls._provenance(group, membership, key)
            cls._add_entitlement_provenance(provenance, entitlement)
            provenance_by_key[key] = provenance

        calculation = optimize_value_plan(total_quantity=total_quantity, total_cif=total_cif, products=products)
        return PlanningGroupPreviewResult(calculation=calculation, provenance_by_key=provenance_by_key)

    @classmethod
    def preview_live_value_optimization(
        cls,
        *,
        group: PlanningGroup,
        total_quantity: Decimal,
        total_cif: Decimal,
        entitlement_service: PlanningEntitlementService | None = None,
    ) -> PlanningGroupPreviewResult:
        service = entitlement_service or PlanningEntitlementService()
        entitlements = service.optimizer_entitlements_for_group(group)
        return cls.preview_value_optimization(
            group=group, total_quantity=total_quantity, total_cif=total_cif, entitlements=entitlements
        )


    @classmethod
    def preview_live(
        cls,
        *,
        group: PlanningGroup,
        total_quantity: Decimal,
        total_cif: Decimal,
        entitlement_service: PlanningEntitlementService | None = None,
    ) -> PlanningGroupPreviewResult:
        if group.planning_mode == PlanningGroup.VALUE_OPTIMIZATION:
            return cls.preview_live_value_optimization(
                group=group, total_quantity=total_quantity, total_cif=total_cif, entitlement_service=entitlement_service
            )
        if group.planning_mode in {PlanningGroup.QUANTITY_SPLIT, PlanningGroup.FIXED_RATE_SPLIT, PlanningGroup.FLEXIBLE_RATE_SPLIT}:
            return cls.preview_live_split(
                group=group, total_quantity=total_quantity, total_cif=total_cif, entitlement_service=entitlement_service
            )
        if group.planning_mode == PlanningGroup.PRIORITY_BASED_QUANTITY:
            return cls.preview_live_priority_quantity(
                group=group, total_quantity=total_quantity, total_cif=total_cif, entitlement_service=entitlement_service
            )
        raise ValueError(f"Unsupported planning mode: {group.planning_mode}")

    @classmethod
    def preview_live_split(
        cls,
        *,
        group: PlanningGroup,
        total_quantity: Decimal,
        total_cif: Decimal,
        entitlement_service: PlanningEntitlementService | None = None,
    ) -> PlanningGroupPreviewResult:
        service = entitlement_service or PlanningEntitlementService()
        entitlements = service.optimizer_entitlements_for_group(group)
        splits: list[SplitInput] = []
        provenance_by_key: dict[str, dict[str, Any]] = {}
        memberships = group.items.filter(is_active=True).select_related("canonical_item").order_by("priority", "canonical_item__name", "pk")
        for membership in memberships:
            entitlement = entitlements.get(membership.canonical_item_id)
            key = str((entitlement or {}).get("key") or f"planning-group-item:{membership.pk}")
            split_percentage = membership.split_percentage or group.split_percentage or Decimal("0.00")
            rate = cls._member_rate(membership, group)
            original_quantity = (Decimal(total_quantity) * Decimal(split_percentage) / Decimal("100")).quantize(Decimal("0.001"))
            max_quantity = Decimal(str((entitlement or {}).get("max_quantity", "0.000")))
            splits.append(SplitInput(
                key=key,
                canonical_item_name=membership.canonical_item.name,
                sion_norm=str((entitlement or {}).get("sion_norm") or ""),
                split_percentage=Decimal(split_percentage),
                original_quantity=min(original_quantity, max_quantity) if entitlement else Decimal("0.000"),
                used_quantity=Decimal("0.000"),
                rate_mode="FLEXIBLE" if membership.rate_mode == PlanningGroupItem.FLEXIBLE_RATE else "FIXED",
                current_rate=rate,
                min_rate=cls._member_min_rate(membership, group),
                max_rate=cls._member_max_rate(membership, group),
                priority=membership.priority,
            ))
            provenance = cls._provenance(group, membership, key)
            if entitlement:
                cls._add_entitlement_provenance(provenance, entitlement)
            provenance_by_key[key] = provenance

        split_result = optimize_split_plan(total_quantity=total_quantity, total_cif=total_cif, splits=splits)
        allocations = tuple(
            ValueOptimizationAllocation(
                key=bucket.key,
                canonical_item_name=bucket.canonical_item_name,
                sion_norm=bucket.sion_norm,
                max_quantity=bucket.original_quantity,
                rate=bucket.applied_rate,
                quantity=bucket.remaining_quantity,
                cif=bucket.remaining_cif,
                status="allocated" if bucket.remaining_quantity > Decimal("0.000") and not bucket.validation_messages else "blocked",
                reason="; ".join(bucket.validation_messages),
            )
            for bucket in split_result.buckets
        )
        calculation = ValueOptimizationResult(
            total_quantity=split_result.total_quantity,
            total_cif=split_result.total_cif,
            allocations=allocations,
            utilized_quantity=split_result.remaining_quantity,
            utilized_cif=split_result.optimized_remaining_split_cif,
            remaining_quantity=split_result.unallocated_quantity,
            remaining_cif=split_result.unallocated_cif,
            is_feasible=split_result.is_feasible,
            residual_explanation=split_result.residual_explanation,
        )
        return PlanningGroupPreviewResult(calculation=calculation, provenance_by_key=provenance_by_key)


    @classmethod
    def preview_live_priority_quantity(
        cls,
        *,
        group: PlanningGroup,
        total_quantity: Decimal,
        total_cif: Decimal,
        entitlement_service: PlanningEntitlementService | None = None,
    ) -> PlanningGroupPreviewResult:
        service = entitlement_service or PlanningEntitlementService()
        entitlements = service.optimizer_entitlements_for_group(group)
        allocations: list[ValueOptimizationAllocation] = []
        provenance_by_key: dict[str, dict[str, Any]] = {}
        remaining_quantity = Decimal(total_quantity).quantize(Decimal("0.001"))
        remaining_cif = Decimal(total_cif).quantize(Decimal("0.01"))
        for membership in group.items.filter(is_active=True).select_related("canonical_item").order_by("priority", "canonical_item__name", "pk"):
            entitlement = entitlements.get(membership.canonical_item_id)
            key = str((entitlement or {}).get("key") or f"planning-group-item:{membership.pk}")
            rate = cls._member_rate(membership, group)
            max_quantity = Decimal(str((entitlement or {}).get("max_quantity", "0.000"))).quantize(Decimal("0.001"))
            quantity = Decimal("0.000")
            cif = Decimal("0.00")
            status = "blocked"
            reason = "No eligible entitlement was supplied for this canonical item."
            if entitlement and rate > Decimal("0.00") and remaining_quantity > Decimal("0.000") and remaining_cif > Decimal("0.00"):
                quantity = min(max_quantity, remaining_quantity, (remaining_cif / rate).quantize(Decimal("0.001")))
                cif = (quantity * rate).quantize(Decimal("0.01"))
                status = "allocated" if quantity > Decimal("0.000") else "unallocated"
                reason = ""
                remaining_quantity = max(Decimal("0.000"), (remaining_quantity - quantity).quantize(Decimal("0.001")))
                remaining_cif = max(Decimal("0.00"), (remaining_cif - cif).quantize(Decimal("0.01")))
            elif entitlement and rate <= Decimal("0.00"):
                reason = "Rate must be positive."
            allocations.append(ValueOptimizationAllocation(
                key=key, canonical_item_name=membership.canonical_item.name,
                sion_norm=str((entitlement or {}).get("sion_norm") or ""),
                max_quantity=max_quantity, rate=rate, quantity=quantity, cif=cif, status=status, reason=reason,
            ))
            provenance = cls._provenance(group, membership, key)
            if entitlement:
                cls._add_entitlement_provenance(provenance, entitlement)
            provenance_by_key[key] = provenance
        utilized_quantity = (Decimal(total_quantity).quantize(Decimal("0.001")) - remaining_quantity).quantize(Decimal("0.001"))
        utilized_cif = (Decimal(total_cif).quantize(Decimal("0.01")) - remaining_cif).quantize(Decimal("0.01"))
        calculation = ValueOptimizationResult(
            total_quantity=Decimal(total_quantity).quantize(Decimal("0.001")),
            total_cif=Decimal(total_cif).quantize(Decimal("0.01")),
            allocations=tuple(allocations), utilized_quantity=utilized_quantity, utilized_cif=utilized_cif,
            remaining_quantity=remaining_quantity, remaining_cif=remaining_cif, is_feasible=True,
            residual_explanation="Eligible quantity is allocated by configured PlanningGroup priority until quantity or CIF is exhausted.",
        )
        return PlanningGroupPreviewResult(calculation=calculation, provenance_by_key=provenance_by_key)

    @staticmethod
    def _add_entitlement_provenance(provenance: dict[str, Any], entitlement: Mapping[str, Any]) -> None:
        provenance.update({
            "license_id": entitlement.get("license_id"),
            "import_item_id": entitlement.get("import_item_id"),
            "sion_id": entitlement.get("sion_id"),
            "sion_norm": entitlement.get("sion_norm"),
            "hsn": entitlement.get("hsn"),
            "eligibility_status": "ELIGIBLE" if bool(entitlement.get("is_eligible", True)) else "BLOCKED",
            "blocking_reasons": list(entitlement.get("blocking_reasons") or []),
            "warnings": list(entitlement.get("warnings") or []),
            "direct_sale_source_status": entitlement.get("direct_sale_source_status"),
            "source_transaction_refs": dict(entitlement.get("source_transaction_refs") or {}),
            "calculation_version": entitlement.get("calculation_version"),
            "calculated_at": entitlement.get("calculated_at"),
        })

    @staticmethod
    def _blocked_input(membership: PlanningGroupItem, key: str, reason: str) -> ValueOptimizationInput:
        rate = membership.rate or Decimal("0.00")
        return ValueOptimizationInput(
            key=key,
            canonical_item_name=membership.canonical_item.name,
            sion_norm="",
            max_quantity=Decimal("0.000"),
            rate=rate,
            priority=membership.priority,
            is_eligible=False,
            ineligibility_reason=reason,
        )

    @staticmethod
    def _member_rate(membership: PlanningGroupItem, group: PlanningGroup) -> Decimal:
        if membership.rate is not None:
            return Decimal(membership.rate)
        if membership.rate_mode == PlanningGroupItem.FLEXIBLE_RATE and membership.min_rate is not None:
            return Decimal(membership.min_rate)
        if membership.min_rate is not None and membership.max_rate is not None and membership.min_rate == membership.max_rate:
            return Decimal(membership.min_rate)
        if membership.rate_mode == PlanningGroupItem.INHERIT_RATE:
            if group.rate_mode == PlanningGroup.FIXED_RATE and group.min_rate is not None and group.max_rate == group.min_rate:
                return Decimal(group.min_rate)
            if group.rate_mode == PlanningGroup.FLEXIBLE_RATE and group.min_rate is not None:
                return Decimal(group.min_rate)
        return Decimal("0.00")

    @staticmethod
    def _member_min_rate(membership: PlanningGroupItem, group: PlanningGroup) -> Decimal | None:
        if membership.min_rate is not None:
            return Decimal(membership.min_rate)
        if membership.rate_mode == PlanningGroupItem.INHERIT_RATE and group.min_rate is not None:
            return Decimal(group.min_rate)
        if membership.rate_mode == PlanningGroupItem.FIXED_RATE and membership.rate is not None:
            return Decimal(membership.rate)
        return None

    @staticmethod
    def _member_max_rate(membership: PlanningGroupItem, group: PlanningGroup) -> Decimal | None:
        if membership.max_rate is not None:
            return Decimal(membership.max_rate)
        if membership.rate_mode == PlanningGroupItem.INHERIT_RATE and group.max_rate is not None:
            return Decimal(group.max_rate)
        if membership.rate_mode == PlanningGroupItem.FIXED_RATE and membership.rate is not None:
            return Decimal(membership.rate)
        return None

    @staticmethod
    def _provenance(group: PlanningGroup, membership: PlanningGroupItem, key: str) -> dict[str, Any]:
        return {
            "allocation_key": key,
            "planning_group": group.pk,
            "planning_group_name": group.name,
            "planning_group_item": membership.pk,
            "canonical_item": membership.canonical_item_id,
            "planning_mode": group.planning_mode,
            "group_priority": group.priority,
            "member_priority": membership.priority,
        }

    @staticmethod
    @transaction.atomic
    def create_plan_line_from_allocation(
        *,
        license: LicenseDetailsModel,
        import_item: LicenseImportItemsModel,
        allocation_key: str,
        item_name: ItemNameModel,
        allocation_quantity: Decimal,
        allocation_cif: Decimal,
        planning_group: PlanningGroup,
        planning_group_item: PlanningGroupItem,
        provenance: Mapping[str, Any] | None = None,
    ) -> LicenseItemPlan:
        merged_provenance = dict(provenance or {})
        merged_provenance.update({
            "allocation_key": allocation_key,
            "planning_group": planning_group.pk,
            "planning_group_name": planning_group.name,
            "planning_group_item": planning_group_item.pk,
            "canonical_item": item_name.pk,
            "planning_mode": planning_group.planning_mode,
        })
        rate = Decimal("0.00")
        if allocation_quantity:
            rate = (Decimal(allocation_cif) / Decimal(allocation_quantity)).quantize(Decimal("0.01"))
        return LicenseItemPlan.objects.create(
            license=license,
            import_item=import_item,
            item_name=item_name,
            planned_quantity=allocation_quantity,
            planned_cif_fc=allocation_cif,
            unit_price=rate,
            planning_group=planning_group,
            planning_group_item=planning_group_item,
            allocation_provenance=merged_provenance,
        )
