"""Rule LIC-NULL-001 / RND-001: thresholds and rounding policy. Values are the pre-existing ones (no behaviour change)."""
from decimal import ROUND_HALF_UP, Decimal

# LIC-NULL-001: a licence is "null" when its live CIF balance (USD) is below this. Used by flag writers and the Active/Expiring/Dashboard reports.
NULL_BALANCE_THRESHOLD = Decimal("100")
# CONFLICT C1 (docs/clean-rules/CONFLICTING_RULES.md): licence list, Active DFIA / licence reports and Item Pivot default
# currently use 200. Kept as-is pending owner approval; unify by pointing this at NULL_BALANCE_THRESHOLD.
REPORT_NULL_BALANCE_THRESHOLD = Decimal("200")

# RND-001: money (CIF FC USD, CIF INR, FOB INR) = 2dp HALF_UP. Other methods in the codebase are documented conflicts, not yet migrated.
MONEY_PLACES = Decimal("0.01")
MONEY_ROUNDING = ROUND_HALF_UP


def quantize_money(value) -> Decimal:
    return Decimal(str(value)).quantize(MONEY_PLACES, rounding=MONEY_ROUNDING)


# LIC-009: a licence is expired when its expiry date is strictly before `today` (expiry day itself is still valid).
# Caller passes `today` so each surface keeps its existing clock (date.today() vs timezone.now().date()).
def is_license_expired(expiry_date, today) -> bool:
    return bool(expiry_date and expiry_date < today)


# LIC-011/013: "expiring soon" window in days. Other windows (15/60-day item-report grace, 30-day active grace) are
# documented conflicts C-3 pending owner approval and are NOT unified here.
EXPIRING_SOON_DAYS = 30
# Dashboard "critical" expiry band (was the FE literal EXPIRY_CRITICAL_DAYS = 7).
CRITICAL_EXPIRY_DAYS = 7


# LIC-012 (owner decision 2027-01-01): "active" is strict everywhere. A licence is expired the day after its expiry date.
# Reports may add an EXPLICIT opt-in window of recently expired licences instead of a hidden 15/30/60-day grace.
MAX_RECENTLY_EXPIRED_DAYS = 365


def parse_recent_expired_days(raw) -> int:
    """Query-param value -> whole days in [0, MAX_RECENTLY_EXPIRED_DAYS]; anything invalid means 0 (strict)."""
    try:
        return max(0, min(int(str(raw).strip()), MAX_RECENTLY_EXPIRED_DAYS))
    except (TypeError, ValueError):
        return 0


def active_licence_q(today, recent_expired_days: int = 0, prefix: str = ""):
    """Q for 'active' licences. `prefix` reaches the licence from the queried model (e.g. "license__").

    Strict (0): not expired by date and flagged active. With an opt-in window the expiry floor moves back N days and
    recently expired licences are included even though the nightly task has already cleared is_active for them.
    """
    from datetime import timedelta

    from django.db.models import Q

    floor = today - timedelta(days=recent_expired_days)
    q = Q(**{f"{prefix}license_expiry_date__gte": floor})
    flag = Q(**{f"{prefix}flags__is_active": True})
    if recent_expired_days:
        flag |= Q(**{f"{prefix}flags__is_expired": True})
    return q & flag
