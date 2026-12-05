"""Pure split-planning optimizer for fixed and flexible rate buckets.

This module is deliberately independent of Django models, API request state,
and React. Persistence and transaction lifecycle integration can call this
service after policy decisions and schema changes are approved.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Sequence

QTY = Decimal("0.001")
MONEY = Decimal("0.01")
ZERO_QTY = Decimal("0.000")
ZERO_MONEY = Decimal("0.00")
MIN_POSITIVE_RATE = Decimal("0.01")

RateMode = Literal["FIXED", "FLEXIBLE"]


@dataclass(frozen=True)
class ValueOptimizationInput:
    key: str
    canonical_item_name: str
    sion_norm: str
    max_quantity: Decimal
    rate: Decimal
    priority: int = 0
    is_eligible: bool = True
    ineligibility_reason: str = ""


@dataclass(frozen=True)
class ValueOptimizationAllocation:
    key: str
    canonical_item_name: str
    sion_norm: str
    max_quantity: Decimal
    rate: Decimal
    quantity: Decimal
    cif: Decimal
    status: str
    reason: str


@dataclass(frozen=True)
class ValueOptimizationResult:
    total_quantity: Decimal
    total_cif: Decimal
    allocations: tuple[ValueOptimizationAllocation, ...]
    utilized_quantity: Decimal
    utilized_cif: Decimal
    remaining_quantity: Decimal
    remaining_cif: Decimal
    is_feasible: bool
    residual_explanation: str


@dataclass(frozen=True)
class SplitInput:
    key: str
    canonical_item_name: str
    sion_norm: str
    split_percentage: Decimal
    original_quantity: Decimal
    used_quantity: Decimal
    rate_mode: RateMode
    current_rate: Decimal
    min_rate: Decimal | None = None
    max_rate: Decimal | None = None
    allotted_quantity: Decimal = ZERO_QTY
    boe_quantity: Decimal = ZERO_QTY
    linked_boe_quantity: Decimal = ZERO_QTY
    priority: int = 0


@dataclass(frozen=True)
class SplitBucketResult:
    key: str
    canonical_item_name: str
    sion_norm: str
    split_percentage: Decimal
    original_quantity: Decimal
    used_quantity: Decimal
    allotted_quantity: Decimal
    boe_quantity: Decimal
    consumed_quantity: Decimal
    remaining_quantity: Decimal
    quantity_overutilized_by: Decimal
    rate_mode: RateMode
    original_rate: Decimal
    applied_rate: Decimal
    proposed_rate: Decimal | None
    current_rate_cif: Decimal
    utilized_cif: Decimal
    remaining_cif: Decimal
    rate_adjustment_status: str
    validation_messages: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SplitPlanResult:
    total_quantity: Decimal
    total_cif: Decimal
    buckets: tuple[SplitBucketResult, ...]
    original_split_cif: Decimal
    utilized_quantity: Decimal
    remaining_quantity: Decimal
    utilized_cif: Decimal
    optimized_remaining_split_cif: Decimal
    unallocated_cif: Decimal
    unallocated_quantity: Decimal
    is_feasible: bool
    has_overutilization: bool
    residual_explanation: str


def _require_decimal(name: str, value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be a Decimal")
    return value


def _require_non_negative(name: str, value: Decimal) -> None:
    if value < Decimal("0"):
        raise ValueError(f"{name} must be non-negative")


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def _qty(value: Decimal) -> Decimal:
    return value.quantize(QTY, rounding=ROUND_HALF_UP)


def _floor_qty(value: Decimal) -> Decimal:
    return _qty(value) if value > ZERO_QTY else ZERO_QTY


def _floor_money(value: Decimal) -> Decimal:
    return _money(value) if value > ZERO_MONEY else ZERO_MONEY


def _raw_cif(quantity: Decimal, rate: Decimal) -> Decimal:
    return quantity * rate


def _allocate_display_cif(
    ordered_products: Sequence[ValueOptimizationInput],
    quantities: dict[str, Decimal],
    target_cif: Decimal,
) -> dict[str, Decimal]:
    raw_values = {product.key: _raw_cif(quantities[product.key], product.rate) for product in ordered_products}
    rounded = {key: _money(value) for key, value in raw_values.items()}
    difference = _money(target_cif - sum(rounded.values(), ZERO_MONEY))
    if difference == ZERO_MONEY:
        return rounded
    eligible_keys = [product.key for product in ordered_products if quantities[product.key] > ZERO_QTY]
    if not eligible_keys:
        return rounded
    fractional_order = sorted(
        eligible_keys,
        key=lambda key: abs(raw_values[key] - rounded[key]),
        reverse=True,
    )
    rounded[fractional_order[0]] = _money(rounded[fractional_order[0]] + difference)
    return rounded


def _clamp_flexible_rate(rate: Decimal, split: SplitInput) -> tuple[Decimal, list[str]]:
    messages: list[str] = []
    min_rate = _require_decimal("min_rate", split.min_rate) or MIN_POSITIVE_RATE
    max_rate = _require_decimal("max_rate", split.max_rate)
    if min_rate <= ZERO_MONEY:
        messages.append("Flexible minimum rate must be positive.")
        min_rate = MIN_POSITIVE_RATE
    if max_rate is not None and min_rate > max_rate:
        messages.append("Flexible rate minimum exceeds maximum.")
        return split.current_rate, messages
    proposed = max(rate, min_rate)
    if max_rate is not None:
        proposed = min(proposed, max_rate)
    return proposed, messages


def _quantity_for_rate_budget(base: dict) -> Decimal:
    return _qty(base["remaining_quantity"] + base["consumed_quantity"])


def _rate_bounds(split: SplitInput) -> tuple[Decimal, Decimal | None, list[str]]:
    messages: list[str] = []
    min_rate = _require_decimal("min_rate", split.min_rate) or MIN_POSITIVE_RATE
    max_rate = _require_decimal("max_rate", split.max_rate)
    if min_rate <= ZERO_MONEY:
        messages.append("Flexible minimum rate must be positive.")
        min_rate = MIN_POSITIVE_RATE
    if max_rate is not None and min_rate > max_rate:
        messages.append("Flexible rate minimum exceeds maximum.")
    return min_rate, max_rate, messages


def _propose_flexible_rates(
    ordered_splits: Sequence[SplitInput],
    bases: dict[str, dict],
    flexible_cif_budget: Decimal,
) -> dict[str, Decimal]:
    flexible_splits = [split for split in ordered_splits if split.rate_mode == "FLEXIBLE"]
    if not flexible_splits:
        return {}

    rates: dict[str, Decimal] = {}
    adjustable: set[str] = set()
    allocated_cif = ZERO_MONEY

    for split in flexible_splits:
        quantity = _quantity_for_rate_budget(bases[split.key])
        if quantity <= ZERO_QTY:
            rates[split.key] = split.current_rate
            continue
        min_rate, max_rate, _messages = _rate_bounds(split)
        rates[split.key] = min_rate
        allocated_cif += _money(quantity * min_rate)
        if max_rate is None or min_rate < max_rate:
            adjustable.add(split.key)

    remaining_budget = _floor_money(flexible_cif_budget - allocated_cif)
    while adjustable and remaining_budget > ZERO_MONEY:
        adjustable_quantity = sum((_quantity_for_rate_budget(bases[key]) for key in adjustable), ZERO_QTY)
        if adjustable_quantity <= ZERO_QTY:
            break
        rate_increment = remaining_budget / adjustable_quantity
        if rate_increment <= ZERO_MONEY:
            break

        consumed_budget = ZERO_MONEY
        capped: set[str] = set()
        for split in flexible_splits:
            if split.key not in adjustable:
                continue
            quantity = _quantity_for_rate_budget(bases[split.key])
            _min_rate, max_rate, _messages = _rate_bounds(split)
            proposed_rate = rates[split.key] + rate_increment
            if max_rate is not None and proposed_rate >= max_rate:
                proposed_rate = max_rate
                capped.add(split.key)
            consumed_budget += _money(quantity * (proposed_rate - rates[split.key]))
            rates[split.key] = proposed_rate

        if consumed_budget <= ZERO_MONEY:
            break
        remaining_budget = _floor_money(remaining_budget - consumed_budget)
        adjustable -= capped
        if not capped:
            break

    return {key: _money(rate) for key, rate in rates.items()}


def _consumed_quantity(split: SplitInput) -> Decimal:
    # Approved planning lifecycle: confirmed allotment consumes planning
    # entitlement immediately. BOE quantity linked to that allotment is customs
    # actual evidence and must not deduct the same quantity again. Direct usage
    # and direct BOE quantities consume separately from the allotment draw.
    direct_boe_quantity = _floor_qty(_qty(split.boe_quantity) - _qty(split.linked_boe_quantity))
    return _qty(_qty(split.used_quantity) + _qty(split.allotted_quantity) + direct_boe_quantity)


def optimize_value_plan(
    *,
    total_quantity: Decimal,
    total_cif: Decimal,
    products: Sequence[ValueOptimizationInput],
) -> ValueOptimizationResult:
    """Optimize a value-based planning group without mutating state.

    The calculation keeps product identity separate from the commercial group.
    It first maximizes eligible quantity using the lowest rates, then improves
    CIF utilization by exchanging lower-rate quantity for higher-rate quantity
    where product-specific entitlement permits it.
    """
    _require_decimal("total_quantity", total_quantity)
    _require_decimal("total_cif", total_cif)
    _require_non_negative("total_quantity", total_quantity)
    _require_non_negative("total_cif", total_cif)
    total_quantity = _qty(total_quantity)
    total_cif = _money(total_cif)

    ordered_products = tuple(sorted(products, key=lambda product: (product.priority, product.key)))
    keys = [product.key for product in ordered_products]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate value-optimization product key")
    for product in ordered_products:
        _require_decimal("max_quantity", product.max_quantity)
        _require_decimal("rate", product.rate)
        _require_non_negative("max_quantity", product.max_quantity)

    quantities = {product.key: ZERO_QTY for product in ordered_products}
    eligible = [product for product in ordered_products if product.is_eligible and product.rate > ZERO_MONEY]
    blocked_messages = [
        product.ineligibility_reason or "Product is not eligible for this planning group."
        for product in ordered_products
        if not product.is_eligible
    ]
    invalid_rate_messages = [
        f"{product.canonical_item_name} has a non-positive rate."
        for product in ordered_products
        if product.is_eligible and product.rate <= ZERO_MONEY
    ]

    remaining_quantity_to_allocate = total_quantity
    remaining_cif_budget = total_cif
    for product in sorted(eligible, key=lambda product: (product.rate, product.priority, product.key)):
        if remaining_quantity_to_allocate <= ZERO_QTY or remaining_cif_budget <= ZERO_MONEY:
            break
        rate_limited_quantity = _qty(remaining_cif_budget / product.rate)
        quantity = min(_qty(product.max_quantity), remaining_quantity_to_allocate, rate_limited_quantity)
        quantities[product.key] = _floor_qty(quantity)
        remaining_quantity_to_allocate = _floor_qty(remaining_quantity_to_allocate - quantities[product.key])
        remaining_cif_budget = _floor_money(remaining_cif_budget - _money(quantities[product.key] * product.rate))

    residual_cif_to_spend = _floor_money(total_cif - sum((_money(quantities[p.key] * p.rate) for p in eligible), ZERO_MONEY))
    high_rate_products = sorted(eligible, key=lambda product: (product.rate, -product.priority, product.key), reverse=True)
    low_rate_products = sorted(eligible, key=lambda product: (product.rate, product.priority, product.key))
    while residual_cif_to_spend > ZERO_MONEY:
        changed = False
        for high in high_rate_products:
            high_room = _floor_qty(_qty(high.max_quantity) - quantities[high.key])
            if high_room <= ZERO_QTY:
                continue
            for low in low_rate_products:
                if low.key == high.key or low.rate >= high.rate or quantities[low.key] <= ZERO_QTY:
                    continue
                rate_delta = high.rate - low.rate
                swap_quantity = min(
                    high_room,
                    quantities[low.key],
                    _qty(residual_cif_to_spend / rate_delta),
                )
                if swap_quantity <= ZERO_QTY:
                    continue
                quantities[high.key] = _qty(quantities[high.key] + swap_quantity)
                quantities[low.key] = _floor_qty(quantities[low.key] - swap_quantity)
                residual_cif_to_spend = _floor_money(residual_cif_to_spend - _money(swap_quantity * rate_delta))
                changed = True
                break
            if changed:
                break
        if not changed:
            break

    raw_utilized_cif = sum((_raw_cif(quantities[product.key], product.rate) for product in ordered_products), ZERO_MONEY)
    utilized_quantity = _qty(sum(quantities.values(), ZERO_QTY))
    utilized_cif = min(_money(raw_utilized_cif), total_cif)
    display_cif = _allocate_display_cif(ordered_products, quantities, utilized_cif)
    remaining_quantity = _floor_qty(total_quantity - utilized_quantity)
    remaining_cif = _floor_money(total_cif - utilized_cif)

    allocations = []
    for product in ordered_products:
        status = "allocated" if quantities[product.key] > ZERO_QTY else "unallocated"
        reason = ""
        if not product.is_eligible:
            status = "blocked"
            reason = product.ineligibility_reason or "Product is not eligible for this planning group."
        elif product.rate <= ZERO_MONEY:
            status = "blocked"
            reason = "Rate must be positive."
        allocations.append(
            ValueOptimizationAllocation(
                key=product.key,
                canonical_item_name=product.canonical_item_name,
                sion_norm=product.sion_norm,
                max_quantity=_qty(product.max_quantity),
                rate=product.rate,
                quantity=quantities[product.key],
                cif=display_cif[product.key],
                status=status,
                reason=reason,
            )
        )

    if invalid_rate_messages:
        explanation = " ".join(invalid_rate_messages)
    elif remaining_quantity > ZERO_QTY and remaining_cif > ZERO_MONEY:
        explanation = "Residual quantity and CIF remain because eligible product entitlements are insufficient."
    elif remaining_quantity > ZERO_QTY:
        explanation = "Residual quantity remains because eligible CIF is exhausted before quantity."
    elif remaining_cif > ZERO_MONEY:
        explanation = "Residual CIF remains because the eligible rate mix and product entitlements cannot spend more CIF."
    else:
        explanation = "Eligible quantity and CIF are fully utilized within the configured value-optimization constraints."
    if blocked_messages and remaining_cif > ZERO_MONEY:
        explanation = f"{explanation} Blocked products: {'; '.join(blocked_messages)}"

    return ValueOptimizationResult(
        total_quantity=total_quantity,
        total_cif=total_cif,
        allocations=tuple(allocations),
        utilized_quantity=utilized_quantity,
        utilized_cif=utilized_cif,
        remaining_quantity=remaining_quantity,
        remaining_cif=remaining_cif,
        is_feasible=not invalid_rate_messages and utilized_cif <= total_cif and utilized_quantity <= total_quantity,
        residual_explanation=explanation,
    )


def _expected_quantity(total_quantity: Decimal, split: SplitInput) -> Decimal:
    return _qty(total_quantity * split.split_percentage / Decimal("100"))


def _base_bucket(split: SplitInput, total_quantity: Decimal) -> dict:
    for name in (
        "split_percentage", "original_quantity", "used_quantity", "current_rate",
        "min_rate", "max_rate", "allotted_quantity", "boe_quantity", "linked_boe_quantity",
    ):
        _require_decimal(name, getattr(split, name))
    original_quantity = _qty(split.original_quantity)
    expected_quantity = _expected_quantity(total_quantity, split)
    consumed_quantity = _consumed_quantity(split)
    overused_by = _floor_qty(consumed_quantity - original_quantity)
    remaining_quantity = _floor_qty(original_quantity - consumed_quantity)
    messages: list[str] = []
    if original_quantity != expected_quantity:
        messages.append(
            "Original quantity must match the quantity-based split target "
            f"{expected_quantity} for {split.split_percentage}% of total quantity."
        )
    if _qty(split.linked_boe_quantity) > _qty(split.boe_quantity):
        messages.append("Linked BOE quantity cannot exceed total BOE quantity.")
    if overused_by > ZERO_QTY:
        messages.append(f"Split bucket is overutilized by {overused_by} quantity units.")
    return {
        "original_quantity": original_quantity,
        "used_quantity": _qty(split.used_quantity),
        "allotted_quantity": _qty(split.allotted_quantity),
        "boe_quantity": _qty(split.boe_quantity),
        "consumed_quantity": consumed_quantity,
        "remaining_quantity": remaining_quantity,
        "overused_by": overused_by,
        "messages": messages,
    }


def optimize_split_plan(
    *,
    total_quantity: Decimal,
    total_cif: Decimal,
    splits: Sequence[SplitInput],
) -> SplitPlanResult:
    """Return a deterministic split plan preview without mutating state.

    Percentages are quantity-based. Fixed rates are protected. Flexible rates
    are proposed to maximize feasible CIF utilization without exceeding total
    CIF and without inventing extra quantity.
    """
    _require_decimal("total_quantity", total_quantity)
    _require_decimal("total_cif", total_cif)
    total_quantity = _qty(total_quantity)
    total_cif = _money(total_cif)

    ordered_splits = tuple(sorted(splits, key=lambda x: x.priority))
    bases = {split.key: _base_bucket(split, total_quantity) for split in ordered_splits}
    fixed_remaining_cif = ZERO_MONEY
    fixed_utilized_cif = ZERO_MONEY
    flexible_remaining_qty = ZERO_QTY
    flexible_consumed_qty = ZERO_QTY
    flexible_count = 0

    for split in ordered_splits:
        base = bases[split.key]
        if split.rate_mode == "FIXED":
            fixed_remaining_cif += _money(base["remaining_quantity"] * split.current_rate)
            fixed_utilized_cif += _money(base["consumed_quantity"] * split.current_rate)
        elif split.rate_mode == "FLEXIBLE":
            flexible_remaining_qty += base["remaining_quantity"]
            flexible_consumed_qty += base["consumed_quantity"]
            flexible_count += 1
        else:
            raise ValueError(f"Unsupported rate mode: {split.rate_mode}")

    flexible_cif_budget = _floor_money(total_cif - fixed_remaining_cif - fixed_utilized_cif)
    flexible_rates = _propose_flexible_rates(ordered_splits, bases, flexible_cif_budget)

    buckets: list[SplitBucketResult] = []
    for split in ordered_splits:
        base = bases[split.key]
        messages = list(base["messages"])
        current_rate_cif = _money(base["remaining_quantity"] * split.current_rate)
        if split.rate_mode == "FIXED":
            applied_rate = split.current_rate
            proposed_rate = None
            status = "protected_fixed_rate"
        else:
            proposed, rate_messages = _clamp_flexible_rate(
                flexible_rates.get(split.key, split.current_rate),
                split,
            )
            messages.extend(rate_messages)
            applied_rate = proposed
            proposed_rate = proposed
            status = "proposal_requires_confirmation" if proposed != split.current_rate else "within_flexible_rate_policy"

        utilized_cif = _money(base["consumed_quantity"] * applied_rate)
        remaining_cif = _money(base["remaining_quantity"] * applied_rate)
        buckets.append(
            SplitBucketResult(
                key=split.key,
                canonical_item_name=split.canonical_item_name,
                sion_norm=split.sion_norm,
                split_percentage=split.split_percentage,
                original_quantity=base["original_quantity"],
                used_quantity=base["used_quantity"],
                allotted_quantity=base["allotted_quantity"],
                boe_quantity=base["boe_quantity"],
                consumed_quantity=base["consumed_quantity"],
                remaining_quantity=base["remaining_quantity"],
                quantity_overutilized_by=base["overused_by"],
                rate_mode=split.rate_mode,
                original_rate=split.current_rate,
                applied_rate=applied_rate,
                proposed_rate=proposed_rate,
                current_rate_cif=current_rate_cif,
                utilized_cif=utilized_cif,
                remaining_cif=remaining_cif,
                rate_adjustment_status=status,
                validation_messages=tuple(messages),
            )
        )

    bucket_tuple = tuple(buckets)
    original_split_cif = _money(sum((b.original_quantity * b.original_rate for b in bucket_tuple), ZERO_MONEY))
    utilized_quantity = _qty(sum((b.consumed_quantity for b in bucket_tuple), ZERO_QTY))
    remaining_quantity = _qty(sum((b.remaining_quantity for b in bucket_tuple), ZERO_QTY))
    utilized_cif = _money(sum((b.utilized_cif for b in bucket_tuple), ZERO_MONEY))
    remaining_split_cif = _money(sum((b.remaining_cif for b in bucket_tuple), ZERO_MONEY))
    assigned_quantity = _qty(utilized_quantity + remaining_quantity)
    unallocated_quantity = _floor_qty(total_quantity - assigned_quantity)
    unallocated_cif = _floor_money(total_cif - utilized_cif - remaining_split_cif)
    has_overutilization = any(b.quantity_overutilized_by > ZERO_QTY for b in bucket_tuple)
    has_invalid_bucket = any(b.validation_messages for b in bucket_tuple)
    exceeds_cif = utilized_cif + remaining_split_cif > total_cif

    if exceeds_cif:
        explanation = "Planned CIF exceeds eligible CIF and must be reduced before confirmation."
    elif has_overutilization:
        explanation = "One or more split buckets are overutilized; remaining values are floored for display only."
    elif unallocated_cif > ZERO_MONEY:
        explanation = (
            "Residual CIF remains because quantity, fixed-rate, flexible-rate, and split constraints "
            "do not permit a higher feasible allocation."
        )
    else:
        explanation = "Eligible CIF is fully allocated within the configured split constraints."

    return SplitPlanResult(
        total_quantity=total_quantity,
        total_cif=total_cif,
        buckets=bucket_tuple,
        original_split_cif=original_split_cif,
        utilized_quantity=utilized_quantity,
        remaining_quantity=remaining_quantity,
        utilized_cif=utilized_cif,
        optimized_remaining_split_cif=remaining_split_cif,
        unallocated_cif=unallocated_cif,
        unallocated_quantity=unallocated_quantity,
        is_feasible=not has_invalid_bucket and not has_overutilization and not exceeds_cif,
        has_overutilization=has_overutilization,
        residual_explanation=explanation,
    )
