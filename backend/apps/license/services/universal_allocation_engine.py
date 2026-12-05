"""Generic allocation primitives for licence planning.

The engine works only from explicit configuration data.  It has no knowledge
of SION codes, commodities, HSN examples, product names, or report columns.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP


ZERO_QTY = Decimal("0.000")
ZERO_MONEY = Decimal("0.00")
ZERO_RATE = Decimal("0.000000")
HUNDRED = Decimal("100.00")

SUPPORTED_PERCENTAGE_BASES = {
    "INITIAL_TOTAL_IMPORT_QUANTITY",
    "INITIAL_ELIGIBLE_QUANTITY",
    "AVAILABLE_QUANTITY",
    "INITIAL_TOTAL_IMPORT_CIF",
    "AVAILABLE_BALANCE_CIF",
    "CONFIGURED_VALUE_BASIS",
}
SUPPORTED_ALLOCATION_METHODS = {"PERCENTAGE_SPLIT"}
SUPPORTED_SHORTFALL_BEHAVIOURS = {"KEEP_UNALLOCATED", "MANUAL_REVIEW", "CARRY_FORWARD_TO_NEXT_RULE"}


class UniversalAllocationError(ValueError):
    """Raised when a declarative allocation configuration is invalid."""


@dataclass(frozen=True)
class AllocationSource:
    source_id: str
    quantity: Decimal
    cif: Decimal
    unit: str
    currency: str
    eligible_quantity: Decimal | None = None
    available_quantity: Decimal | None = None
    eligible_cif: Decimal | None = None
    available_cif: Decimal | None = None
    configured_value_basis: Decimal | None = None


@dataclass(frozen=True)
class AllocationTarget:
    target_id: str
    percentage: Decimal
    priority: int
    unit_price: Decimal | None = None
    min_rate: Decimal | None = None
    max_rate: Decimal | None = None
    quantity_capacity: Decimal | None = None
    cif_capacity: Decimal | None = None
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AllocationRequest:
    source: AllocationSource
    targets: list[AllocationTarget]
    percentage_basis: str
    allocation_method: str
    shortfall_behaviour: str
    rounding_quantity: Decimal = ZERO_QTY
    rounding_money: Decimal = ZERO_MONEY
    rounding_rate: Decimal = ZERO_RATE


@dataclass(frozen=True)
class AllocationDetail:
    source_id: str
    target_id: str
    quantity: Decimal
    cif: Decimal
    actual_rate: Decimal
    priority: int
    rule_reference: str = ""
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AllocationReconciliation:
    source_quantity: Decimal
    allocated_quantity: Decimal
    unallocated_quantity: Decimal
    quantity_difference: Decimal
    source_cif: Decimal
    allocated_cif: Decimal
    unallocated_cif: Decimal
    cif_difference: Decimal


@dataclass(frozen=True)
class AllocationResult:
    details: list[AllocationDetail]
    unallocated_quantity: Decimal
    unallocated_cif: Decimal
    reconciliation: AllocationReconciliation
    warnings: list[str] = field(default_factory=list)


class UniversalAllocationEngine:
    """Execute supported allocation methods from declarative inputs."""

    def allocate(self, request: AllocationRequest) -> AllocationResult:
        self._validate_request(request)
        if request.allocation_method == "PERCENTAGE_SPLIT":
            return self._allocate_percentage_split(request)
        raise UniversalAllocationError(f"Unsupported allocation method: {request.allocation_method}")

    def _allocate_percentage_split(self, request: AllocationRequest) -> AllocationResult:
        basis_quantity = self._quantity_basis(request)
        basis_cif = self._cif_basis(request)
        remaining_cif = _money(request.source.cif)
        remaining_quantity = _moneyless(request.source.quantity)
        details: list[AllocationDetail] = []
        warnings: list[str] = []
        carry = ZERO_QTY if basis_cif is None else ZERO_MONEY
        carry_enabled = request.shortfall_behaviour == "CARRY_FORWARD_TO_NEXT_RULE"

        for target in sorted(request.targets, key=lambda row: (row.priority, row.target_id)):
            if basis_cif is None:
                requested = _moneyless(basis_quantity * target.percentage / HUNDRED) + carry
                quantity = requested
                cif, actual_rate, capped = self._target_cif(quantity, remaining_cif, target)
            else:
                requested = _money(basis_cif * target.percentage / HUNDRED) + carry
                cif = min(
                    requested, remaining_cif,
                    target.cif_capacity if target.cif_capacity is not None else remaining_cif,
                )
                quantity, actual_rate, capped = self._target_quantity_from_cif(cif, target)
            quantity_limit = min(remaining_quantity, target.quantity_capacity) if target.quantity_capacity is not None else remaining_quantity
            if quantity > quantity_limit:
                warnings.append(f"{target.target_id}: quantity capped by configuration.")
                quantity = quantity_limit
                cif, actual_rate, capped = self._target_cif(quantity, remaining_cif, target)

            cif_limit = min(remaining_cif, target.cif_capacity) if target.cif_capacity is not None else remaining_cif
            if cif > cif_limit:
                cif = _money(cif_limit)
                capped = True
            actual_rate = _rate(cif / quantity) if quantity else ZERO_RATE
            if quantity and target.min_rate is not None and actual_rate < target.min_rate:
                raise UniversalAllocationError(f"{target.target_id}: calculated rate is below the configured minimum.")
            allocated_in_basis = quantity if basis_cif is None else cif
            shortfall = max(requested - allocated_in_basis, ZERO_MONEY)
            if capped or shortfall:
                warnings.append(f"{target.target_id}: allocation capped by rate or capacity.")

            remaining_cif -= cif
            remaining_quantity -= quantity
            details.append(AllocationDetail(
                source_id=request.source.source_id,
                target_id=target.target_id,
                quantity=quantity,
                cif=cif,
                actual_rate=actual_rate,
                priority=target.priority,
                metadata={
                    **target.metadata,
                    "percentage": str(target.percentage),
                    "percentage_basis": request.percentage_basis,
                    "basis_value": str(basis_cif if basis_cif is not None else basis_quantity),
                    "rate_or_capacity_capped": capped or bool(shortfall),
                    "requested_in_basis": str(requested),
                    "carried_in": str(carry),
                    "shortfall_in_basis": str(shortfall),
                },
            ))
            if carry_enabled:
                carry = shortfall

        allocated_quantity = sum((row.quantity for row in details), ZERO_QTY)
        allocated_cif = sum((row.cif for row in details), ZERO_MONEY)
        unallocated_quantity = _moneyless(max(request.source.quantity - allocated_quantity, ZERO_QTY))
        unallocated_cif = _money(max(request.source.cif - allocated_cif, ZERO_MONEY))
        reconciliation = AllocationReconciliation(
            source_quantity=_moneyless(request.source.quantity),
            allocated_quantity=_moneyless(allocated_quantity),
            unallocated_quantity=unallocated_quantity,
            quantity_difference=_moneyless(request.source.quantity - allocated_quantity - unallocated_quantity),
            source_cif=_money(request.source.cif),
            allocated_cif=_money(allocated_cif),
            unallocated_cif=unallocated_cif,
            cif_difference=_money(request.source.cif - allocated_cif - unallocated_cif),
        )
        if request.shortfall_behaviour == "MANUAL_REVIEW" and (unallocated_quantity or unallocated_cif):
            warnings.append("Unallocated quantity or CIF requires manual review.")
        return AllocationResult(
            details=details,
            unallocated_quantity=unallocated_quantity,
            unallocated_cif=unallocated_cif,
            reconciliation=reconciliation,
            warnings=warnings,
        )

    def _target_quantity_from_cif(
        self,
        cif: Decimal,
        target: AllocationTarget,
    ) -> tuple[Decimal, Decimal, bool]:
        rate = target.unit_price or target.max_rate
        if rate is None or rate <= ZERO_RATE:
            raise UniversalAllocationError(f"{target.target_id}: CIF-basis allocations require a positive unit price or maximum rate.")
        capped = False
        actual_rate = rate
        if target.max_rate is not None and actual_rate > target.max_rate:
            actual_rate = target.max_rate
            capped = True
        if actual_rate <= ZERO_RATE:
            raise UniversalAllocationError(f"{target.target_id}: the configured rate cap must be positive for a CIF basis.")
        quantity = _moneyless(cif / actual_rate)
        if target.cif_capacity is not None and cif > target.cif_capacity:
            cif = _money(target.cif_capacity)
            quantity = _moneyless(cif / actual_rate)
            capped = True
        return quantity, _rate(actual_rate), capped

    def _target_cif(
        self,
        quantity: Decimal,
        remaining_cif: Decimal,
        target: AllocationTarget,
    ) -> tuple[Decimal, Decimal, bool]:
        if quantity <= ZERO_QTY:
            return ZERO_MONEY, ZERO_RATE, False
        if target.unit_price is not None:
            rate = min(target.unit_price, target.max_rate) if target.max_rate is not None else target.unit_price
            return _money(quantity * rate), _rate(rate), rate != target.unit_price

        candidate_rate = remaining_cif / quantity if quantity else ZERO_RATE
        rate = candidate_rate
        capped = False
        if target.max_rate is not None and rate > target.max_rate:
            rate = target.max_rate
            capped = True
        if target.min_rate is not None and rate < target.min_rate:
            raise UniversalAllocationError(f"{target.target_id}: calculated rate is below the configured minimum.")
        return _money(quantity * rate), _rate(rate), capped

    def _quantity_basis(self, request: AllocationRequest) -> Decimal:
        if request.percentage_basis == "INITIAL_TOTAL_IMPORT_QUANTITY":
            return request.source.quantity
        if request.percentage_basis == "INITIAL_ELIGIBLE_QUANTITY":
            return request.source.eligible_quantity if request.source.eligible_quantity is not None else request.source.quantity
        if request.percentage_basis == "AVAILABLE_QUANTITY":
            return request.source.available_quantity if request.source.available_quantity is not None else request.source.quantity
        return request.source.quantity

    def _cif_basis(self, request: AllocationRequest) -> Decimal | None:
        if request.percentage_basis == "INITIAL_TOTAL_IMPORT_CIF":
            return request.source.cif
        if request.percentage_basis == "AVAILABLE_BALANCE_CIF":
            return request.source.available_cif if request.source.available_cif is not None else request.source.cif
        if request.percentage_basis == "CONFIGURED_VALUE_BASIS":
            if request.source.configured_value_basis is None:
                raise UniversalAllocationError("Configured value basis is required for CONFIGURED_VALUE_BASIS allocations.")
            return request.source.configured_value_basis
        return None

    def _validate_request(self, request: AllocationRequest) -> None:
        if request.allocation_method not in SUPPORTED_ALLOCATION_METHODS:
            raise UniversalAllocationError(f"Unsupported allocation method: {request.allocation_method}")
        if request.percentage_basis not in SUPPORTED_PERCENTAGE_BASES:
            raise UniversalAllocationError(f"Unsupported percentage basis: {request.percentage_basis}")
        if request.shortfall_behaviour not in SUPPORTED_SHORTFALL_BEHAVIOURS:
            raise UniversalAllocationError(f"Unsupported shortfall behaviour: {request.shortfall_behaviour}")
        values = (
            request.source.quantity, request.source.cif, request.source.eligible_quantity, request.source.available_quantity,
            request.source.eligible_cif, request.source.available_cif, request.source.configured_value_basis,
        )
        if any(value is not None and (not value.is_finite() or value < 0) for value in values):
            raise UniversalAllocationError("Source quantity and CIF must be non-negative.")
        seen = set()
        for target in request.targets:
            if target.target_id in seen:
                raise UniversalAllocationError("Target identifiers must be unique.")
            seen.add(target.target_id)
            if target.percentage < Decimal("0"):
                raise UniversalAllocationError(f"{target.target_id}: percentage must be non-negative.")
            if target.unit_price is not None and target.unit_price < ZERO_MONEY:
                raise UniversalAllocationError(f"{target.target_id}: unit price must be non-negative.")
            if target.min_rate is not None and target.max_rate is not None and target.min_rate > target.max_rate:
                raise UniversalAllocationError(f"{target.target_id}: minimum rate cannot exceed maximum rate.")
        total_percentage = sum((target.percentage for target in request.targets), Decimal("0"))
        if total_percentage > HUNDRED:
            raise UniversalAllocationError("Percentage split exceeds 100%.")


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _moneyless(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _rate(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.000000"), rounding=ROUND_HALF_UP)
