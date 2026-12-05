from pathlib import Path
from datetime import date
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.license.views.ledger_upload import LedgerUploadView
from apps.license.tasks import process_single_license_task
from apps.bill_of_entry.models import BillOfEntryModel
from apps.core.models import PortModel
from scripts.parse_ledger import bulk_get_or_create_boe_details

# Committed ICEGATE-format sample exports. These live in the repo (rather than a
# developer-local ``ledgers/`` directory) so the suite is hermetic and runs on a
# clean checkout. They deliberately reproduce the real-world quirks the parser
# has to survive: UTF-8 BOM, non-breaking spaces, multi-page continuation
# headers, and 9-digit licence/IEC numbers that need zero-padding.
LEDGER_FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "ledgers"


@pytest.mark.parametrize(
    ("filename", "expected_license_numbers"),
    [
        ("L1.csv", ["0311051667", "5211018767"]),
        ("L2.csv", ["0310834974", "0310835522"]),
        ("l3.csv", ["0311054528", "0311007151"]),
    ],
)
def test_ledger_upload_parser_accepts_icegate_csv_exports(filename, expected_license_numbers):
    path = LEDGER_FIXTURE_DIR / filename
    uploaded_file = SimpleUploadedFile(filename, path.read_bytes(), content_type="text/csv")

    parsed = LedgerUploadView()._parse_file(uploaded_file)

    assert [item["lic_no"] for item in parsed] == expected_license_numbers
    assert all(item["row"] for item in parsed)


@pytest.mark.django_db
def test_ledger_upload_endpoint_accepts_sample_icegate_csv_exports(authenticated_client):
    ledger_dir = LEDGER_FIXTURE_DIR
    expected_license_numbers = [
        "0311051667",
        "5211018767",
        "0310834974",
        "0310835522",
        "0311054528",
        "0311007151",
    ]

    files = [
        (ledger_dir / filename).open("rb")
        for filename in ("L1.csv", "L2.csv", "l3.csv")
    ]
    try:
        response = authenticated_client.post(
            reverse("license:upload-ledger"),
            {"ledger": files},
            format="multipart",
        )
    finally:
        for file_obj in files:
            file_obj.close()

    assert response.status_code == status.HTTP_200_OK
    assert response.data["licenses"] == expected_license_numbers
    assert response.data["stats"] == {
        "files_processed": 3,
        "files_failed": 0,
        "total_licenses": len(expected_license_numbers),
    }
    for result in response.data["results"]:
        assert result["success"] is True
        assert result["failed"] == []


@pytest.mark.django_db
def test_ledger_upload_session_auth_requires_csrf_token(test_user):
    client = APIClient(enforce_csrf_checks=True)
    assert client.login(username="testuser", password="testpass123!")

    response = client.post(reverse("license:upload-ledger"), {}, format="multipart")

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "CSRF" in str(response.data["detail"])


@pytest.mark.django_db
def test_ledger_upload_bearer_auth_does_not_require_csrf_token(test_user):
    token = RefreshToken.for_user(test_user).access_token
    client = APIClient(enforce_csrf_checks=True)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    response = client.post(reverse("license:upload-ledger"), {}, format="multipart")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "error": "No files uploaded. Please upload at least one CSV file."
    }


def test_async_ledger_upload_dispatches_the_registered_worker_task(monkeypatch):
    """Async uploads must not import the removed legacy task name."""
    path = LEDGER_FIXTURE_DIR / "L1.csv"
    uploaded_file = SimpleUploadedFile("L1.csv", path.read_bytes(), content_type="text/csv")
    dispatched = []

    class TaskResult:
        id = "ledger-task-1"

    def dispatch(*, args, queue):
        dispatched.append((args, queue))
        return TaskResult()

    monkeypatch.setattr(process_single_license_task, "apply_async", dispatch)

    response = LedgerUploadView()._handle_async([uploaded_file], 50 * 1024 * 1024)

    assert response.status_code == status.HTTP_202_ACCEPTED
    assert len(dispatched) == 2
    assert all(queue == "celery" for _, queue in dispatched)


@pytest.mark.parametrize("failed_index", [0, 1])
def test_async_ledger_upload_keeps_trackable_tasks_when_a_dispatch_fails(monkeypatch, failed_index):
    path = LEDGER_FIXTURE_DIR / "L1.csv"
    uploaded_file = SimpleUploadedFile("L1.csv", path.read_bytes(), content_type="text/csv")
    attempted_licences = []

    def dispatch(*, args, queue):
        licence = args[0]["lic_no"]
        attempted_licences.append(licence)
        if len(attempted_licences) - 1 == failed_index:
            raise RuntimeError("broker connection details")
        return SimpleNamespace(id="accepted-task")

    monkeypatch.setattr(process_single_license_task, "apply_async", dispatch)

    response = LedgerUploadView()._handle_async([uploaded_file], 50 * 1024 * 1024)

    assert response.status_code == status.HTTP_202_ACCEPTED
    assert len(attempted_licences) == 2
    assert response.data["file_tasks"] == [{
        "file": "L1.csv", "total": 1,
        "tasks": [{"task_id": "accepted-task", "license": attempted_licences[1 - failed_index]}],
    }]
    assert response.data["errors"] == [{
        "file": "L1.csv",
        "error": f"Could not queue licence {attempted_licences[failed_index]}.",
    }]


@pytest.mark.django_db
def test_ledger_boe_upsert_updates_port_for_matching_number_and_date():
    old_port = PortModel.objects.create(code="INOLD1")
    uploaded_port = PortModel.objects.create(code="INNEW1")
    boe = BillOfEntryModel.objects.create(
        bill_of_entry_number="1234567",
        bill_of_entry_date=date(2026, 8, 27),
        port=old_port,
    )

    result = bulk_get_or_create_boe_details(
        [{
            "be_number": "1234567",
            "be_date": date(2026, 8, 27),
            "port": uploaded_port.code,
        }],
        {uploaded_port.code: uploaded_port},
    )

    boe.refresh_from_db()
    assert BillOfEntryModel.objects.filter(
        bill_of_entry_number="1234567", bill_of_entry_date=date(2026, 8, 27)
    ).count() == 1
    assert boe.port_id == uploaded_port.id
    assert result["1234567"].pk == boe.pk
