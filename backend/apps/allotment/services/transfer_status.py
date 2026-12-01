from django.utils import timezone


def latest_transfer(transfers):
    """Use initiation time only. Stored rows have no authoritative tie breaker."""
    if not transfers or any(row.transfer_initiation_date is None for row in transfers):
        return None
    latest_time = max(row.transfer_initiation_date for row in transfers)
    latest = [row for row in transfers if row.transfer_initiation_date == latest_time]
    if len(latest) != 1:
        return None

    return latest[0]


def summarize_transfer(transfer):
    if transfer is None:
        return None, "Status Unavailable"
    status = (transfer.transfer_status or "").strip().casefold()
    labels = {
        "approved": "Accepted",
        "pending acceptance": "Pending Acceptance",
        "transfer - pending acceptance": "Pending Acceptance",
    }
    return (
        transfer.to_company.name if transfer.to_company else None,
        labels.get(status, "Status Unavailable"),
    )


def latest_transfer_summary(transfers):
    return summarize_transfer(latest_transfer(transfers))


def format_transfer_status(transfer, *, lookup_state="", has_history=False):
    if lookup_state == "unavailable":
        return "Status Unavailable"
    if lookup_state == "no_transfer":
        return "Status Unavailable" if has_history else "No Transfer"
    party, status = summarize_transfer(transfer)
    if not party or status == "Status Unavailable":
        return "Status Unavailable"
    date = transfer.transfer_date or timezone.localtime(transfer.transfer_initiation_date).date()
    label = "Pending" if status == "Pending Acceptance" else status
    return f"{party} - {date:%d-%m-%Y} - {label}"
