from decimal import Decimal

from apps.core.business_rules.policy import NULL_BALANCE_THRESHOLD, REPORT_NULL_BALANCE_THRESHOLD, quantize_money


def test_thresholds_preserve_existing_values():
    assert NULL_BALANCE_THRESHOLD == Decimal("100")
    assert REPORT_NULL_BALANCE_THRESHOLD == Decimal("200")


def test_quantize_money_half_up_boundaries():
    assert quantize_money("1.005") == Decimal("1.01")
    assert quantize_money(Decimal("2.004")) == Decimal("2.00")
    assert quantize_money(1.5) == Decimal("1.50")


def test_is_license_expired_strict_and_none():
    from datetime import date

    from apps.core.business_rules.policy import is_license_expired
    t = date(2027, 1, 1)
    assert is_license_expired(date(2026, 12, 31), t)
    assert not is_license_expired(t, t)
    assert not is_license_expired(None, t)
