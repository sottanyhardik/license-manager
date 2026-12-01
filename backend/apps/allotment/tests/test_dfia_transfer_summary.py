from datetime import date, datetime, timedelta
from types import SimpleNamespace

from apps.allotment.services.transfer_status import format_transfer_status, latest_transfer, latest_transfer_summary


def transfer(date, name, status):
    return SimpleNamespace(
        transfer_initiation_date=date,
        to_company=SimpleNamespace(name=name),
        transfer_status=status,
    )


def test_pending_transferee_supersedes_previous_accepted_party():
    date = datetime(2026, 10, 1)
    accepted = transfer(date, "Previous party", "Approved")
    pending = transfer(date + timedelta(days=1), "Latest party", "Transfer - Pending Acceptance")
    assert latest_transfer_summary([pending, accepted]) == ("Latest party", "Pending Acceptance")
    assert latest_transfer_summary([accepted]) == ("Previous party", "Accepted")


def test_ambiguous_and_missing_history_are_unavailable():
    date = datetime(2026, 10, 1)
    accepted = transfer(date, "First party", "Approved")
    for rows in ([], [accepted, transfer(date, "Second party", "Approved")],
                 [accepted, transfer(None, "Second party", "Approved")]):
        assert latest_transfer_summary(rows) == (None, "Status Unavailable")


def test_unknown_status_retains_the_verified_party():
    row = transfer(datetime(2026, 10, 1), "Known party", "Unknown")
    assert latest_transfer_summary([row]) == ("Known party", "Status Unavailable")

def test_accepted_format_and_missing_party():
    row = transfer(datetime(2026, 10, 1), "Verified party", "Approved")
    row.transfer_date = date(2026, 10, 2)
    assert format_transfer_status(latest_transfer([row])) == "Verified party - 02-10-2026 - Accepted"
    row.to_company = None
    assert format_transfer_status(latest_transfer([row])) == "Status Unavailable"
