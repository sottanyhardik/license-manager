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
