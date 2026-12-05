"""Authoritative planning entitlement facade for live licence import items.

This service is intentionally a thin orchestration layer over existing licence
import item balances and mapping/SION relationships. It gives planning,
preview, allotment validation, pivots, and reconciliation one structured result
shape without replacing the protected balance engine.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.db.models import Prefetch, QuerySet
from django.utils import timezone

from apps.core.constants import DEC_0, DEC_000
from apps.core.models import ItemNameModel
from apps.license.models import LicenseImportItemsModel, PlanningGroup
from apps.license.services.balance_calculator import ItemBalanceCalculator

QTY_PLACES = Decimal("0.001")
CIF_PLACES = Decimal("0.01")


def _decimal(value: Any, default: Decimal = DEC_0) -> Decimal:
    if value is None:
        return default
    return Decimal(str(value))


def _qty(value: Any) -> Decimal:
    return _decimal(value, DEC_000).quantize(QTY_PLACES, rounding=ROUND_HALF_UP)


def _cif(value: Any) -> Decimal:
    return _decimal(value, DEC_0).quantize(CIF_PLACES, rounding=ROUND_HALF_UP)


def _normalized_name(value: str | None) -> str:
    return " ".join(str(value or "").strip().upper().split())


@dataclass(frozen=True)
class PlanningEntitlementResult:
    license_id: int | None
    license_number: str
    import_item_id: int | None
    canonical_item_id: int | None
    canonical_item_name: str
    hsn: str
    original_description: str
    sion_id: int | None
    sion_norm: str
    sion_description: str
    total_cif: Decimal
    total_quantity: Decimal
    debited_cif: Decimal
    debited_quantity: Decimal
    outstanding_allotted_cif: Decimal
    outstanding_allotted_quantity: Decimal
    direct_sale_cif: Decimal
    direct_sale_quantity: Decimal
    direct_sale_source_status: str
    available_cif: Decimal
    available_quantity: Decimal
    eligibility_status: str
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source_transaction_refs: dict[str, list[int]] = field(default_factory=dict)
    calculated_at: str = field(default_factory=lambda: timezone.now().isoformat())
    calculation_version: str = "planning-entitlement-v1"

    @property
    def is_eligible(self) -> bool:
        return self.eligibility_status == PlanningEntitlementService.ELIGIBLE

    def as_optimizer_entitlement(self) -> dict[str, Any]:
        return {
            "key": f"import-item:{self.import_item_id}:canonical:{self.canonical_item_id}",
            "license_id": self.license_id,
            "import_item_id": self.import_item_id,
            "canonical_item_id": self.canonical_item_id,
            "canonical_item_name": self.canonical_item_name,
            "hsn": self.hsn,
            "original_description": self.original_description,
            "sion_id": self.sion_id,
            "sion_norm": self.sion_norm,
            "max_quantity": self.available_quantity,
            "max_cif": self.available_cif,
            "is_eligible": self.is_eligible,
            "ineligibility_reason": ";".join(self.blocking_reasons),
            "blocking_reasons": list(self.blocking_reasons),
            "warnings": list(self.warnings),
            "direct_sale_source_status": self.direct_sale_source_status,
            "source_transaction_refs": {key: list(value) for key, value in self.source_transaction_refs.items()},
            "calculated_at": self.calculated_at,
            "calculation_version": self.calculation_version,
        }


class PlanningEntitlementService:
    ELIGIBLE = "ELIGIBLE"
    BLOCKED = "BLOCKED"
    PENDING_REVIEW = "PENDING_REVIEW"
    PARTIALLY_ELIGIBLE = "PARTIALLY_ELIGIBLE"
    EXCEPTION = "EXCEPTION"

    OWNER_EXCLUDED_CANONICAL_NAMES = {"FOOD FLAVOUR"}

    def for_import_item(
        self,
        import_item: LicenseImportItemsModel,
        *,
        canonical_item: ItemNameModel | None = None,
    ) -> PlanningEntitlementResult:
        canonical_item = canonical_item or import_item.items.order_by("pk").first()
        sion = self._sion_for(import_item, canonical_item)
        total_quantity = _qty(import_item.quantity)
        stored_debited_quantity = _qty(import_item.debited_quantity)
        outstanding_allotted_quantity = _qty(import_item.allotted_quantity)
        direct_sale_evidence = ItemBalanceCalculator.direct_sale_source_evidence(import_item)
        direct_sale_quantity = _qty(direct_sale_evidence["quantity"])
        debited_quantity = max(DEC_000, _qty(stored_debited_quantity - direct_sale_quantity))
        if direct_sale_quantity and abs(stored_debited_quantity - direct_sale_quantity) <= Decimal("0.005"):
            debited_quantity = DEC_000
        available_quantity = max(
            DEC_000,
            _qty(total_quantity - debited_quantity - outstanding_allotted_quantity - direct_sale_quantity),
        )

        total_cif = _cif(import_item.cif_fc)
        stored_debited_cif = _cif(import_item.debited_value)
        outstanding_allotted_cif = _cif(import_item.allotted_value)
        direct_sale_cif = _cif(direct_sale_evidence["cif_fc"])
        debited_cif = max(DEC_0, _cif(stored_debited_cif - direct_sale_cif))
        if direct_sale_cif and abs(stored_debited_cif - direct_sale_cif) <= Decimal("0.01"):
            debited_cif = DEC_0
        available_cif = max(DEC_0, _cif(total_cif - debited_cif - outstanding_allotted_cif - direct_sale_cif))

        direct_sale_source_status = self._direct_sale_source_status(
            import_item=import_item,
            direct_sale_evidence=direct_sale_evidence,
            available_quantity=available_quantity,
            available_cif=available_cif,
        )
        warnings: list[str] = []
        if direct_sale_source_status == "VERIFIED_ZERO":
            warnings.append("DIRECT_SALE_SOURCE_VERIFIED_ZERO")
        elif direct_sale_source_status == "VERIFIED_SOURCE_ROWS":
            warnings.append("DIRECT_SALE_SOURCE_VERIFIED")
        else:
            warnings.append("MISSING_DIRECT_SALE_SOURCE")
        if stored_debited_quantity != debited_quantity:
            warnings.append("STORED_DEBITED_QUANTITY_INCLUDES_DIRECT_SALE")
        if stored_debited_cif != debited_cif:
            warnings.append("STORED_DEBITED_CIF_INCLUDES_DIRECT_SALE")
        if _qty(import_item.available_quantity) != available_quantity:
            warnings.append("STORED_AVAILABLE_QUANTITY_MISMATCH")
        if _cif(import_item.available_value) != available_cif:
            warnings.append("STORED_AVAILABLE_CIF_MISMATCH")

        blocking_reasons = self._blocking_reasons(import_item, canonical_item, sion, available_quantity, available_cif)
        status = self.BLOCKED if blocking_reasons else self.ELIGIBLE

        return PlanningEntitlementResult(
            license_id=import_item.license_id,
            license_number=getattr(import_item.license, "license_number", "") or "",
            import_item_id=import_item.pk,
            canonical_item_id=getattr(canonical_item, "pk", None),
            canonical_item_name=getattr(canonical_item, "name", "") or "",
            hsn=getattr(import_item.hs_code, "hs_code", "") or "",
            original_description=import_item.description or "",
            sion_id=getattr(sion, "pk", None),
            sion_norm=getattr(sion, "norm_class", "") or "",
            sion_description=getattr(sion, "description", "") or "",
            total_cif=total_cif,
            total_quantity=total_quantity,
            debited_cif=debited_cif,
            debited_quantity=debited_quantity,
            outstanding_allotted_cif=outstanding_allotted_cif,
            outstanding_allotted_quantity=outstanding_allotted_quantity,
            direct_sale_cif=direct_sale_cif,
            direct_sale_quantity=direct_sale_quantity,
            direct_sale_source_status=direct_sale_source_status,
            available_cif=available_cif,
            available_quantity=available_quantity,
            eligibility_status=status,
            blocking_reasons=blocking_reasons,
            warnings=warnings,
            source_transaction_refs={
                "boe_rows": [],
                "open_allotment_rows": [],
                "direct_sale_lines": direct_sale_evidence["line_ids"],
                "direct_sale_trades": direct_sale_evidence["trade_ids"],
            },
        )

    def optimizer_entitlements_for_group(self, group: PlanningGroup) -> dict[int, dict[str, Any]]:
        members = list(
            group.items.filter(is_active=True)
            .select_related("canonical_item")
            .order_by("priority", "pk")
        )
        if not members:
            return {}
        canonical_ids = [member.canonical_item_id for member in members]
        rows = self._base_queryset().filter(items__id__in=canonical_ids).distinct()
        results: dict[int, PlanningEntitlementResult] = {}
        for row in rows:
            row_items = {item.pk: item for item in row.items.all()}
            for member in members:
                canonical_item = row_items.get(member.canonical_item_id)
                if canonical_item is None:
                    continue
                result = self.for_import_item(row, canonical_item=canonical_item)
                existing = results.get(canonical_item.pk)
                if existing is None or result.available_quantity > existing.available_quantity:
                    results[canonical_item.pk] = result
        return {item_id: result.as_optimizer_entitlement() for item_id, result in results.items()}

    def _base_queryset(self) -> QuerySet[LicenseImportItemsModel]:
        return LicenseImportItemsModel.objects.select_related("license", "hs_code").prefetch_related(
            "items",
            Prefetch("license__export_license"),
        )

    def _sion_for(self, import_item: LicenseImportItemsModel, canonical_item: ItemNameModel | None):
        if getattr(import_item, "confirmed_norm_parent", None) is not None:
            return import_item.confirmed_norm_parent.norm
        if canonical_item is not None:
            export = import_item.license.export_license.filter(item=canonical_item, norm_class__isnull=False).first()
            if export is not None:
                return export.norm_class
        export = import_item.license.export_license.filter(norm_class__isnull=False).first()
        return export.norm_class if export is not None else None


    def _direct_sale_source_status(
        self,
        *,
        import_item: LicenseImportItemsModel,
        direct_sale_evidence: dict[str, Any],
        available_quantity: Decimal,
        available_cif: Decimal,
    ) -> str:
        if direct_sale_evidence["row_count"] > 0:
            return "VERIFIED_SOURCE_ROWS"
        stored_available_quantity = _qty(import_item.available_quantity)
        stored_available_cif = _cif(import_item.available_value)
        if stored_available_quantity != available_quantity or stored_available_cif != available_cif:
            return "INCOMPLETE"
        return "VERIFIED_ZERO"

    def _blocking_reasons(
        self,
        import_item: LicenseImportItemsModel,
        canonical_item: ItemNameModel | None,
        sion,
        available_quantity: Decimal,
        available_cif: Decimal,
    ) -> list[str]:
        reasons: list[str] = []
        canonical_name = _normalized_name(getattr(canonical_item, "name", ""))
        if canonical_item is None:
            reasons.append("UNMAPPED_CANONICAL_ITEM")
        if getattr(import_item, "mapping_reapproval_required", False):
            reasons.append("MAPPING_REAPPROVAL_REQUIRED")
        if canonical_name in self.OWNER_EXCLUDED_CANONICAL_NAMES:
            reasons.append("OWNER_EXCLUDED_FROM_PLANNING")
        norm = _normalized_name(getattr(sion, "norm_class", ""))
        description = _normalized_name(getattr(sion, "description", ""))
        if canonical_name.startswith("DIETARY FIBRE") and norm.startswith("E5") and "0802" not in description:
            reasons.append("SION_E5_DESCRIPTION_DOES_NOT_COVER_REQUIRED_0802_REFERENCE")
        if available_quantity <= DEC_000:
            reasons.append("NO_AVAILABLE_QUANTITY")
        if available_cif <= DEC_0:
            reasons.append("NO_AVAILABLE_CIF")
        return reasons
