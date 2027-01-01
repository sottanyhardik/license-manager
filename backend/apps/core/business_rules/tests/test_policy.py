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


def test_parse_recent_expired_days_is_safe():
    from apps.core.business_rules.policy import MAX_RECENTLY_EXPIRED_DAYS, parse_recent_expired_days as p
    assert [p(None), p(""), p("abc"), p("-5"), p("15"), p(30), p("999999")] == [0, 0, 0, 0, 15, 30, MAX_RECENTLY_EXPIRED_DAYS]


import pytest


@pytest.mark.django_db
def test_active_licence_q_strict_and_opt_in_window():
    from datetime import date, timedelta

    from apps.core.business_rules.policy import active_licence_q
    from apps.license.models import LicenseDetailsModel, LicenseFlags

    today = date(2027, 1, 10)

    def lic(num, days_from_today, active, expired):
        lic = LicenseDetailsModel.objects.create(license_number=num, license_expiry_date=today + timedelta(days=days_from_today))
        LicenseFlags.objects.update_or_create(license=lic, defaults={"is_active": active, "is_expired": expired})
        return num

    lic("EXP-TODAY", 0, True, False)       # expiry day itself is still valid
    lic("EXP-FUTURE", 30, True, False)
    lic("EXP-Y1", -1, False, True)         # expired yesterday (nightly task already cleared is_active)
    lic("EXP-Y20", -20, False, True)
    lic("EXP-STALE", -1, True, False)      # nightly task has not run yet: date says expired
    lic("EXP-MANUAL-OFF", 30, False, False)  # manually deactivated, not expired

    names = lambda days: sorted(LicenseDetailsModel.objects.filter(active_licence_q(today, days)).values_list("license_number", flat=True))
    assert names(0) == ["EXP-FUTURE", "EXP-TODAY"]
    # window: expiry floor moves back; recently expired included whether or not the nightly task cleared is_active
    assert names(5) == ["EXP-FUTURE", "EXP-STALE", "EXP-TODAY", "EXP-Y1"]
    assert names(30) == ["EXP-FUTURE", "EXP-STALE", "EXP-TODAY", "EXP-Y1", "EXP-Y20"]   # manual-off (not expired) never included
