from decimal import Decimal

import pytest

from apps.license.services.split_planning_optimizer import (
    SplitInput,
    ValueOptimizationInput,
    optimize_split_plan,
    optimize_value_plan,
)


def mandatory_splits(*, used_item_1=Decimal("0.000"), used_item_2=Decimal("0.000")):
    return [
        SplitInput(
            key="item-1",
            canonical_item_name="Item 1",
            sion_norm="E1",
            split_percentage=Decimal("50"),
            original_quantity=Decimal("500.000"),
            used_quantity=used_item_1,
            rate_mode="FIXED",
            current_rate=Decimal("1.70"),
        ),
        SplitInput(
            key="item-2",
            canonical_item_name="Item 2",
            sion_norm="E1",
            split_percentage=Decimal("50"),
            original_quantity=Decimal("500.000"),
            used_quantity=used_item_2,
            rate_mode="FLEXIBLE",
            current_rate=Decimal("5.00"),
        ),
    ]


def test_required_fixture_optimizes_flexible_rate_to_230_for_exact_cif_utilization():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=mandatory_splits(),
    )

    item_1, item_2 = result.buckets

    assert item_1.remaining_quantity == Decimal("500.000")
    assert item_1.applied_rate == Decimal("1.70")
    assert item_1.remaining_cif == Decimal("850.00")
    assert item_1.rate_adjustment_status == "protected_fixed_rate"

    assert item_2.remaining_quantity == Decimal("500.000")
    assert item_2.current_rate_cif == Decimal("2500.00")
    assert item_2.proposed_rate == Decimal("2.30")
    assert item_2.applied_rate == Decimal("2.30")
    assert item_2.remaining_cif == Decimal("1150.00")
    assert item_2.rate_adjustment_status == "proposal_requires_confirmation"

    assert result.original_split_cif == Decimal("3350.00")
    assert result.optimized_remaining_split_cif == Decimal("2000.00")
    assert result.unallocated_cif == Decimal("0.00")
    assert result.unallocated_quantity == Decimal("0.000")
    assert result.is_feasible is True
    assert result.has_overutilization is False
    assert "fully allocated" in result.residual_explanation.lower()


def test_partial_utilization_uses_optimized_current_rate_and_reconciles_totals():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=mandatory_splits(
            used_item_1=Decimal("400.000"),
            used_item_2=Decimal("100.000"),
        ),
    )

    item_1, item_2 = result.buckets

    assert item_1.original_quantity == Decimal("500.000")
    assert item_1.used_quantity == Decimal("400.000")
    assert item_1.remaining_quantity == Decimal("100.000")
    assert item_1.applied_rate == Decimal("1.70")
    assert item_1.utilized_cif == Decimal("680.00")
    assert item_1.remaining_cif == Decimal("170.00")

    assert item_2.original_quantity == Decimal("500.000")
    assert item_2.used_quantity == Decimal("100.000")
    assert item_2.remaining_quantity == Decimal("400.000")
    assert item_2.proposed_rate == Decimal("2.30")
    assert item_2.applied_rate == Decimal("2.30")
    assert item_2.utilized_cif == Decimal("230.00")
    assert item_2.remaining_cif == Decimal("920.00")

    assert result.utilized_quantity == Decimal("500.000")
    assert result.remaining_quantity == Decimal("500.000")
    assert result.utilized_cif == Decimal("910.00")
    assert result.optimized_remaining_split_cif == Decimal("1090.00")
    assert result.unallocated_cif == Decimal("0.00")
    assert result.has_overutilization is False


def test_allotment_consumes_planning_entitlement_immediately_without_double_counting_boe():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=[
            SplitInput(
                key="item-1",
                canonical_item_name="Item 1",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("0.000"),
                allotted_quantity=Decimal("100.000"),
                boe_quantity=Decimal("100.000"),
                linked_boe_quantity=Decimal("100.000"),
                rate_mode="FIXED",
                current_rate=Decimal("1.70"),
            ),
            SplitInput(
                key="item-2",
                canonical_item_name="Item 2",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("0.000"),
                rate_mode="FLEXIBLE",
                current_rate=Decimal("5.00"),
            ),
        ],
    )

    item_1 = result.buckets[0]
    assert item_1.consumed_quantity == Decimal("100.000")
    assert item_1.allotted_quantity == Decimal("100.000")
    assert item_1.boe_quantity == Decimal("100.000")
    assert item_1.remaining_quantity == Decimal("400.000")
    assert item_1.utilized_cif == Decimal("170.00")
    assert item_1.validation_messages == ()
    assert result.utilized_quantity == Decimal("100.000")


def test_overutilization_is_rejected_and_reported_without_negative_remaining_values():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=[
            SplitInput(
                key="overused",
                canonical_item_name="Overused",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("600.000"),
                rate_mode="FIXED",
                current_rate=Decimal("2.00"),
            )
        ],
    )

    bucket = result.buckets[0]
    assert bucket.remaining_quantity == Decimal("0.000")
    assert bucket.quantity_overutilized_by == Decimal("100.000")
    assert result.has_overutilization is True
    assert result.is_feasible is False
    assert "overutilized" in bucket.validation_messages[0].lower()


def test_decimal_inputs_are_required_for_financial_and_quantity_values():
    with pytest.raises(TypeError):
        optimize_split_plan(
            total_quantity=1000.0,
            total_cif=Decimal("2000.00"),
            splits=[],
        )


def test_quantity_based_split_rejects_original_quantity_that_does_not_match_percentage():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=[
            SplitInput(
                key="item-1",
                canonical_item_name="Item 1",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("600.000"),
                used_quantity=Decimal("0.000"),
                rate_mode="FIXED",
                current_rate=Decimal("1.70"),
            ),
            SplitInput(
                key="item-2",
                canonical_item_name="Item 2",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("400.000"),
                used_quantity=Decimal("0.000"),
                rate_mode="FLEXIBLE",
                current_rate=Decimal("5.00"),
            ),
        ],
    )

    assert result.is_feasible is False
    assert "quantity-based split" in result.buckets[0].validation_messages[0].lower()
    assert "500.000" in result.buckets[0].validation_messages[0]


def test_direct_usage_and_confirmed_allotment_consume_separately_from_linked_boe():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=[
            SplitInput(
                key="item-1",
                canonical_item_name="Item 1",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("50.000"),
                allotted_quantity=Decimal("100.000"),
                boe_quantity=Decimal("75.000"),
                linked_boe_quantity=Decimal("75.000"),
                rate_mode="FIXED",
                current_rate=Decimal("1.70"),
            ),
        ],
    )

    bucket = result.buckets[0]
    assert bucket.consumed_quantity == Decimal("150.000")
    assert bucket.remaining_quantity == Decimal("350.000")
    assert bucket.utilized_cif == Decimal("255.00")


def test_unlinked_boe_consumes_in_addition_to_confirmed_allotment():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("2000.00"),
        splits=[
            SplitInput(
                key="item-1",
                canonical_item_name="Item 1",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("0.000"),
                allotted_quantity=Decimal("100.000"),
                boe_quantity=Decimal("25.000"),
                linked_boe_quantity=Decimal("0.000"),
                rate_mode="FIXED",
                current_rate=Decimal("1.70"),
            ),
        ],
    )

    bucket = result.buckets[0]
    assert bucket.consumed_quantity == Decimal("125.000")
    assert bucket.remaining_quantity == Decimal("375.000")


def test_flexible_budget_redistributes_when_one_bucket_hits_max_rate():
    result = optimize_split_plan(
        total_quantity=Decimal("1000.000"),
        total_cif=Decimal("500.00"),
        splits=[
            SplitInput(
                key="capped",
                canonical_item_name="Capped",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("0.000"),
                rate_mode="FLEXIBLE",
                current_rate=Decimal("1.00"),
                max_rate=Decimal("0.40"),
            ),
            SplitInput(
                key="open",
                canonical_item_name="Open",
                sion_norm="E1",
                split_percentage=Decimal("50"),
                original_quantity=Decimal("500.000"),
                used_quantity=Decimal("0.000"),
                rate_mode="FLEXIBLE",
                current_rate=Decimal("1.00"),
            ),
        ],
    )

    capped, open_bucket = result.buckets
    assert capped.applied_rate == Decimal("0.40")
    assert open_bucket.applied_rate == Decimal("0.60")
    assert result.optimized_remaining_split_cif == Decimal("500.00")
    assert result.unallocated_cif == Decimal("0.00")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("split_percentage", 50.0),
        ("original_quantity", 500.0),
        ("used_quantity", 0.0),
        ("current_rate", 1.7),
        ("min_rate", 0.1),
        ("max_rate", 2.0),
        ("allotted_quantity", 0.0),
        ("boe_quantity", 0.0),
        ("linked_boe_quantity", 0.0),
    ],
)
def test_split_inputs_require_decimal_financial_and_quantity_fields(field, value):
    kwargs = {
        "key": "item-1",
        "canonical_item_name": "Item 1",
        "sion_norm": "E1",
        "split_percentage": Decimal("100"),
        "original_quantity": Decimal("1000.000"),
        "used_quantity": Decimal("0.000"),
        "rate_mode": "FIXED",
        "current_rate": Decimal("1.70"),
    }
    kwargs[field] = value

    with pytest.raises(TypeError):
        optimize_split_plan(
            total_quantity=Decimal("1000.000"),
            total_cif=Decimal("2000.00"),
            splits=[SplitInput(**kwargs)],
        )



def test_value_optimization_wpc_swp_uses_quantity_and_cif_exactly_without_hardcoded_products():
    result = optimize_value_plan(
        total_quantity=Decimal("500.000"),
        total_cif=Decimal("1000.00"),
        products=[
            ValueOptimizationInput(
                key="high-rate-product",
                canonical_item_name="High Rate Product",
                sion_norm="E1",
                max_quantity=Decimal("500.000"),
                rate=Decimal("13.00"),
                priority=1,
            ),
            ValueOptimizationInput(
                key="low-rate-product",
                canonical_item_name="Low Rate Product",
                sion_norm="E1",
                max_quantity=Decimal("500.000"),
                rate=Decimal("1.00"),
                priority=2,
            ),
        ],
    )

    high_rate, low_rate = result.allocations

    assert high_rate.quantity == Decimal("41.667")
    assert high_rate.cif == Decimal("541.67")
    assert low_rate.quantity == Decimal("458.333")
    assert low_rate.cif == Decimal("458.33")
    assert result.utilized_quantity == Decimal("500.000")
    assert result.utilized_cif == Decimal("1000.00")
    assert result.remaining_quantity == Decimal("0.000")
    assert result.remaining_cif == Decimal("0.00")
    assert result.is_feasible is True
    assert "fully utilized" in result.residual_explanation.lower()


def test_value_optimization_explains_insufficient_high_rate_entitlement_residual_cif():
    result = optimize_value_plan(
        total_quantity=Decimal("500.000"),
        total_cif=Decimal("1000.00"),
        products=[
            ValueOptimizationInput(
                key="high-rate-product",
                canonical_item_name="High Rate Product",
                sion_norm="E1",
                max_quantity=Decimal("20.000"),
                rate=Decimal("13.00"),
            ),
            ValueOptimizationInput(
                key="low-rate-product",
                canonical_item_name="Low Rate Product",
                sion_norm="E1",
                max_quantity=Decimal("500.000"),
                rate=Decimal("1.00"),
            ),
        ],
    )

    assert result.allocations[0].quantity == Decimal("20.000")
    assert result.allocations[1].quantity == Decimal("480.000")
    assert result.utilized_quantity == Decimal("500.000")
    assert result.utilized_cif == Decimal("740.00")
    assert result.remaining_quantity == Decimal("0.000")
    assert result.remaining_cif == Decimal("260.00")
    assert result.is_feasible is True
    assert "rate mix" in result.residual_explanation.lower()


def test_value_optimization_excludes_blocked_product_but_keeps_visible_result():
    result = optimize_value_plan(
        total_quantity=Decimal("500.000"),
        total_cif=Decimal("1000.00"),
        products=[
            ValueOptimizationInput(
                key="blocked",
                canonical_item_name="Blocked Product",
                sion_norm="E5",
                max_quantity=Decimal("500.000"),
                rate=Decimal("13.00"),
                is_eligible=False,
                ineligibility_reason="SION_E5_DESCRIPTION_DOES_NOT_COVER_REQUIRED_ITEM",
            ),
            ValueOptimizationInput(
                key="eligible",
                canonical_item_name="Eligible Product",
                sion_norm="E5",
                max_quantity=Decimal("500.000"),
                rate=Decimal("1.00"),
            ),
        ],
    )

    blocked, eligible = result.allocations

    assert blocked.quantity == Decimal("0.000")
    assert blocked.cif == Decimal("0.00")
    assert blocked.status == "blocked"
    assert blocked.reason == "SION_E5_DESCRIPTION_DOES_NOT_COVER_REQUIRED_ITEM"
    assert eligible.quantity == Decimal("500.000")
    assert result.utilized_cif == Decimal("500.00")
    assert result.remaining_cif == Decimal("500.00")
    assert result.is_feasible is True


def test_value_optimization_rejects_non_decimal_inputs():
    with pytest.raises(TypeError):
        optimize_value_plan(
            total_quantity=500.0,
            total_cif=Decimal("1000.00"),
            products=[],
        )



def test_value_optimization_rejects_duplicate_product_keys():
    with pytest.raises(ValueError, match="Duplicate value-optimization product key"):
        optimize_value_plan(
            total_quantity=Decimal("100.000"),
            total_cif=Decimal("100.00"),
            products=[
                ValueOptimizationInput(
                    key="duplicate",
                    canonical_item_name="First Product",
                    sion_norm="E1",
                    max_quantity=Decimal("100.000"),
                    rate=Decimal("2.00"),
                ),
                ValueOptimizationInput(
                    key="duplicate",
                    canonical_item_name="Second Product",
                    sion_norm="E1",
                    max_quantity=Decimal("100.000"),
                    rate=Decimal("1.00"),
                ),
            ],
        )


@pytest.mark.parametrize(
    ("field", "kwargs", "message"),
    [
        ("total_quantity", {"total_quantity": Decimal("-1.000")}, "total_quantity must be non-negative"),
        ("total_cif", {"total_cif": Decimal("-1.00")}, "total_cif must be non-negative"),
        ("max_quantity", {"product_max_quantity": Decimal("-1.000")}, "max_quantity must be non-negative"),
    ],
)
def test_value_optimization_rejects_negative_financial_and_quantity_inputs(field, kwargs, message):
    total_quantity = kwargs.get("total_quantity", Decimal("100.000"))
    total_cif = kwargs.get("total_cif", Decimal("100.00"))
    product_max_quantity = kwargs.get("product_max_quantity", Decimal("100.000"))

    with pytest.raises(ValueError, match=message):
        optimize_value_plan(
            total_quantity=total_quantity,
            total_cif=total_cif,
            products=[
                ValueOptimizationInput(
                    key="product",
                    canonical_item_name="Product",
                    sion_norm="E1",
                    max_quantity=product_max_quantity,
                    rate=Decimal("1.00"),
                )
            ],
        )
