from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

import openpyxl
import pytest
from django.urls import reverse

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.allotment.tasks import _refresh_linked_transfers
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseTransferModel
from apps.license.management.commands.update_license_ownership import fetch_and_update_ownership

COMMAND = "apps.license.management.commands.update_license_ownership"


@pytest.mark.django_db
def test_refresh_and_excel_share_filtered_scope_across_pages(
    authenticated_client, test_allotment, test_license, test_company_2,
):
    test_allotment.company.name = "Vitality Nuts"
    test_allotment.company.save(update_fields=["name"])
    test_company_2.name = "Other Company"
    test_company_2.save(update_fields=["name"])
    test_allotment.is_boe = False
    test_allotment.save(update_fields=["is_boe"])
    different = LicenseDetailsModel.objects.create(license_number="0000000002")
    unrelated = LicenseDetailsModel.objects.create(license_number="0000000003")
    link(test_allotment, test_license.import_license.first())
    link(test_allotment, test_license.import_license.last())
    for company, licence, row_type in (
        (test_allotment.company, different, "AT"),
        (test_company_2, unrelated, "AT"),
        (test_allotment.company, unrelated, "TL"),
    ):
        allotment = AllotmentModel.objects.create(company=company, type=row_type, is_boe=False)
        link(allotment, LicenseImportItemsModel.objects.get_or_create(license=licence, serial_number=1)[0])
    different.ownership.dgft_transfer_lookup = "no_transfer"
    different.ownership.save(update_fields=["dgft_transfer_lookup"])
    params = {"search": "vitality", "type": "AT", "is_boe": "False", "is_allotted": "all", "page_size": 1}
    list_url = reverse("allotment:allotment-list")
    listing = authenticated_client.get(list_url, params)
    assert listing.data["count"] == 2
    assert len(listing.data["results"]) == 1

    url = reverse("allotment:allotment-fetch-dgft")
    summary = {"matching_allotments": 2, "total": 2, "duplicates_skipped": 1}
    with (
        patch(f"{COMMAND}.get_dgft_ownership_credentials", return_value=("app", "session", "csrf", None)),
        patch("apps.allotment.tasks.refresh_allotted_dgft_transfers.delay", return_value=SimpleNamespace(id="job")) as queue,
    ):
        result = authenticated_client.post(url, query_params={**params, "page": 2})
    assert result.status_code == 202, result.data
    scoped_ids, scoped_summary = queue.call_args.args
    assert set(scoped_ids) == {test_license.pk, different.pk}
    assert scoped_summary == summary
    with patch("apps.allotment.tasks.refresh_allotted_dgft_transfers.AsyncResult",
               return_value=SimpleNamespace(state="PROGRESS", info={**summary, "updated": 1, "failed": 0})):
        progress = authenticated_client.get(url, {"token": result.data["token"]})
    assert progress.data == {"state": "running", **summary, "updated": 1, "failed": 0}

    response = authenticated_client.get(reverse("allotment:allotment-download-grouped-export"), {
        **params, "_export": "xlsx",
    })
    assert response.status_code == 200
    sheet = openpyxl.load_workbook(BytesIO(response.content)).active
    expected = {}
    for page in (1, 2):
        row = authenticated_client.get(list_url, {**params, "page": page}).data["results"][0]
        expected.update({item["dfia_number"]: item["transfer_status"] for item in row["dfia_transfers"]})
    dfia_rows = [
        (row[11], row[17]) for row in sheet.values
        if isinstance(row[11], str) and row[11].isdigit()
    ]
    assert len(dfia_rows) == 3
    assert dict(dfia_rows) == expected == {
        test_license.license_number: "Status Unavailable", different.license_number: "No Transfer",
    }


def link(allotment, item):
    return AllotmentItems.objects.create(allotment=allotment, item=item, qty=1, cif_fc=1, cif_inr=1)


@pytest.mark.django_db
def test_empty_scope_never_queues(authenticated_client, test_allotment):
    url = reverse("allotment:allotment-fetch-dgft")
    params = {"type": "AT", "is_boe": "all", "is_allotted": "all"}
    with patch("apps.allotment.tasks.refresh_allotted_dgft_transfers.delay") as queue:
        empty = authenticated_client.post(url, query_params={**params, "search": "nonexistent"})
        unlinked = authenticated_client.post(url, query_params=params)
    assert empty.data == {"detail": "No matching allotments found for DGFT fetching."}
    assert unlinked.data == {"detail": "No DFIA licence numbers found in the filtered allotments."}
    queue.assert_not_called()


@pytest.mark.django_db
def test_worker_refreshes_only_scoped_ids_and_records_partial_failure(test_license):
    second = LicenseDetailsModel.objects.create(license_number="0000000002")
    unrelated = LicenseDetailsModel.objects.create(license_number="0000000003")
    summary = {"matching_allotments": 3, "total": 2, "duplicates_skipped": 1}
    with patch(f"{COMMAND}.fetch_and_update_ownership", side_effect=[
        (True, {"no_transfer": True}, None), (False, None, "Unavailable"),
    ]) as fetch:
        assert _refresh_linked_transfers(Mock(), [test_license.pk, second.pk], summary) == {
            **summary, "updated": 1, "unchanged": 0, "failed": 1,
        }
    assert [call.args[0].pk for call in fetch.call_args_list] == [test_license.pk, second.pk]
    for licence, state in ((test_license, "no_transfer"), (second, "unavailable"), (unrelated, "")):
        licence.ownership.refresh_from_db()
        assert licence.ownership.dgft_transfer_lookup == state


@pytest.mark.django_db
def test_refresh_saves_transfer_without_changing_licence_metadata(test_license):
    payload = {
        "meisScripOriginalOwnerDtls": {"validity": "2000-01-01"},
        "scripTransfer": [{
            "toIEC": test_license.exporter.iec,
            "transferStatus": "Pending Acceptance",
            "transferInitiationDate": "2026-10-01T10:00:00",
        }],
    }
    expiry = test_license.license_expiry_date
    with (
        patch(f"{COMMAND}.get_dgft_ownership_credentials", return_value=("app", "session", "csrf", None)),
        patch(f"{COMMAND}.fetch_scrip_ownership", return_value=Mock(json=lambda: payload)),
    ):
        transfer_data = payload["scripTransfer"][0]
        for status in ("Pending Acceptance", "Approved", "Pending Acceptance"):
            transfer_data["transferStatus"] = status
            assert fetch_and_update_ownership(test_license, transfers_only=True)[0]
    assert LicenseTransferModel.objects.get(license=test_license).transfer_status == "Approved"
    test_license.refresh_from_db()
    assert test_license.license_expiry_date == expiry


@pytest.mark.django_db
def test_detail_fetch_queues_only_current_allotment_and_reuses_transfer_projection(
    authenticated_client, test_allotment, test_license,
):
    other = AllotmentModel.objects.create(company=test_allotment.company, type="AT")
    unrelated = LicenseDetailsModel.objects.create(license_number="0000000977")
    link(other, LicenseImportItemsModel.objects.create(license=unrelated, serial_number=1))
    for item in test_license.import_license.all():
        link(test_allotment, item)
    test_license.ownership.dgft_transfer_lookup = "no_transfer"
    test_license.ownership.save(update_fields=["dgft_transfer_lookup"])

    detail = authenticated_client.get(reverse("allotment:allotment-detail", args=[test_allotment.pk]))
    assert detail.status_code == 200
    assert len(detail.data["allotment_details"]) == 3
    assert all(row["dfia_quantity"] == "1000.000" and row["dfia_usd"] == "10000.00"
               for row in detail.data["allotment_details"])
    assert [(row["dfia_number"], row["transfer_status"]) for row in detail.data["dfia_transfers"]] == [
        (test_license.license_number, "No Transfer"),
    ]

    with (
        patch(f"{COMMAND}.get_dgft_ownership_credentials", return_value=("app", "session", "csrf", None)),
        patch("apps.allotment.tasks.refresh_allotted_dgft_transfers.delay", return_value=SimpleNamespace(id="job")) as queue,
    ):
        response = authenticated_client.post(
            reverse("allotment:allotment-fetch-detail-dgft", args=[test_allotment.pk]),
            {"licence_ids": [unrelated.pk]}, format="json",
        )
    assert response.status_code == 202
    queue.assert_called_once_with([test_license.pk], {
        "matching_allotments": 1, "total": 1, "duplicates_skipped": 2,
    })
