from decimal import Decimal

from apps.license.services.universal_allocation_engine import (
    AllocationRequest,
    AllocationSource,
    AllocationTarget,
    UniversalAllocationEngine,
)


def test_percentage_allocation_keeps_unconfigured_share_unallocated():
    request = AllocationRequest(
        source=AllocationSource(
            source_id="source-a",
            quantity=Decimal("1000.000"),
            cif=Decimal("3000.00"),
            unit="kg",
            currency="usd",
        ),
        targets=[
            AllocationTarget(
                target_id="target-a",
                percentage=Decimal("25.00"),
                unit_price=Decimal("2.00"),
                priority=1,
            ),
            AllocationTarget(
                target_id="target-b",
                percentage=Decimal("35.00"),
                max_rate=Decimal("3.00"),
                priority=2,
            ),
        ],
        percentage_basis="INITIAL_TOTAL_IMPORT_QUANTITY",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="KEEP_UNALLOCATED",
    )

    result = UniversalAllocationEngine().allocate(request)

    assert [row.target_id for row in result.details] == ["target-a", "target-b"]
    assert result.details[0].quantity == Decimal("250.000")
    assert result.details[0].cif == Decimal("500.00")
    assert result.details[1].quantity == Decimal("350.000")
    assert result.details[1].actual_rate == Decimal("3.000000")
    assert result.details[1].cif == Decimal("1050.00")
    assert result.unallocated_quantity == Decimal("400.000")
    assert result.unallocated_cif == Decimal("1450.00")
    assert result.reconciliation.quantity_difference == Decimal("0.000")
    assert result.reconciliation.cif_difference == Decimal("0.00")


def test_dynamic_rate_uses_actual_remaining_rate_when_below_cap():
    request = AllocationRequest(
        source=AllocationSource(
            source_id="source-b",
            quantity=Decimal("100.000"),
            cif=Decimal("250.00"),
            unit="kg",
            currency="usd",
        ),
        targets=[
            AllocationTarget(
                target_id="target-c",
                percentage=Decimal("50.00"),
                unit_price=Decimal("1.00"),
                priority=1,
            ),
            AllocationTarget(
                target_id="target-d",
                percentage=Decimal("50.00"),
                max_rate=Decimal("6.00"),
                priority=2,
            ),
        ],
        percentage_basis="INITIAL_TOTAL_IMPORT_QUANTITY",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="KEEP_UNALLOCATED",
    )

    result = UniversalAllocationEngine().allocate(request)

    assert result.details[1].actual_rate == Decimal("4.000000")
    assert result.details[1].cif == Decimal("200.00")
    assert result.unallocated_quantity == Decimal("0.000")
    assert result.unallocated_cif == Decimal("0.00")


def test_dynamic_rate_preserves_excess_cif_when_cap_is_binding():
    request = AllocationRequest(
        source=AllocationSource(
            source_id="source-c",
            quantity=Decimal("100.000"),
            cif=Decimal("500.00"),
            unit="kg",
            currency="usd",
        ),
        targets=[
            AllocationTarget(
                target_id="target-e",
                percentage=Decimal("50.00"),
                unit_price=Decimal("1.00"),
                priority=1,
            ),
            AllocationTarget(
                target_id="target-f",
                percentage=Decimal("50.00"),
                max_rate=Decimal("3.00"),
                priority=2,
            ),
        ],
        percentage_basis="INITIAL_TOTAL_IMPORT_QUANTITY",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="KEEP_UNALLOCATED",
    )

    result = UniversalAllocationEngine().allocate(request)

    assert result.details[1].actual_rate == Decimal("3.000000")
    assert result.details[1].cif == Decimal("150.00")
    assert result.unallocated_quantity == Decimal("0.000")
    assert result.unallocated_cif == Decimal("300.00")


def test_cif_basis_percentage_allocates_cif_only_when_configured():
    request = AllocationRequest(
        source=AllocationSource(
            source_id="source-value",
            quantity=Decimal("500.000"),
            cif=Decimal("1200.00"),
            unit="kg",
            currency="usd",
            available_cif=Decimal("800.00"),
        ),
        targets=[
            AllocationTarget(
                target_id="target-value-a",
                percentage=Decimal("25.00"),
                unit_price=Decimal("2.00"),
                priority=1,
            ),
            AllocationTarget(
                target_id="target-value-b",
                percentage=Decimal("25.00"),
                max_rate=Decimal("4.00"),
                priority=2,
            ),
        ],
        percentage_basis="AVAILABLE_BALANCE_CIF",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="MANUAL_REVIEW",
    )

    result = UniversalAllocationEngine().allocate(request)

    assert result.details[0].cif == Decimal("200.00")
    assert result.details[0].quantity == Decimal("100.000")
    assert result.details[1].cif == Decimal("200.00")
    assert result.details[1].quantity == Decimal("50.000")
    assert result.unallocated_cif == Decimal("800.00")
    assert result.reconciliation.cif_difference == Decimal("0.00")


def test_configured_value_basis_requires_explicit_snapshot():
    request = AllocationRequest(
        source=AllocationSource(source_id="missing-value", quantity=Decimal("1.000"), cif=Decimal("1.00"), unit="kg", currency="usd"),
        targets=[AllocationTarget(target_id="target", percentage=Decimal("10.00"), unit_price=Decimal("1.00"), priority=1)],
        percentage_basis="CONFIGURED_VALUE_BASIS",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="KEEP_UNALLOCATED",
    )

    try:
        UniversalAllocationEngine().allocate(request)
    except ValueError as exc:
        assert "Configured value basis" in str(exc)
    else:
        raise AssertionError("Expected configured value basis validation error")


def test_initial_total_cif_uses_original_cif_even_when_eligible_cif_is_smaller():
    result = UniversalAllocationEngine().allocate(AllocationRequest(
        source=AllocationSource("source", Decimal("100"), Decimal("400"), "kg", "USD", eligible_cif=Decimal("120")),
        targets=[AllocationTarget("target", Decimal("50"), 1, unit_price=Decimal("4"))],
        percentage_basis="INITIAL_TOTAL_IMPORT_CIF",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="KEEP_UNALLOCATED",
    ))

    assert result.details[0].quantity == Decimal("50.000")
    assert result.details[0].cif == Decimal("200.00")


def test_carry_forward_routes_only_capped_quantity_to_next_priority():
    result = UniversalAllocationEngine().allocate(AllocationRequest(
        source=AllocationSource("source", Decimal("100"), Decimal("500"), "kg", "USD"),
        targets=[
            AllocationTarget("first", Decimal("30"), 1, unit_price=Decimal("3"), quantity_capacity=Decimal("10")),
            AllocationTarget("next", Decimal("50"), 2, unit_price=Decimal("4")),
        ],
        percentage_basis="INITIAL_TOTAL_IMPORT_QUANTITY",
        allocation_method="PERCENTAGE_SPLIT",
        shortfall_behaviour="CARRY_FORWARD_TO_NEXT_RULE",
    ))

    assert [(row.quantity, row.cif) for row in result.details] == [
        (Decimal("10.000"), Decimal("30.00")),
        (Decimal("70.000"), Decimal("280.00")),
    ]
    assert result.details[1].metadata["carried_in"] == "20.000"
    assert result.unallocated_quantity == Decimal("20.000")
    assert result.unallocated_cif == Decimal("190.00")
    assert result.reconciliation.quantity_difference == 0
    assert result.reconciliation.cif_difference == 0
