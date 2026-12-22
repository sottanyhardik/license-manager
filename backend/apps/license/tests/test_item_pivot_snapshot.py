import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.core.models import HeadSIONNormsModel, SionNormClassModel
from apps.license.models import ItemPivotSnapshot, LicenseReplanRequest
from apps.license.services.item_pivot_snapshot import refresh_snapshot, schedule_snapshot
from apps.license.tasks import _snapshot_after_sion_batch

pytestmark = pytest.mark.django_db


def test_refresh_keeps_one_row_per_norm_and_updates_it():
    first = refresh_snapshot("", source="MANUAL")
    second = refresh_snapshot("", source="GLOBAL_JOB", source_ref="abc")
    assert first.pk == second.pk and ItemPivotSnapshot.objects.count() == 1
    row = ItemPivotSnapshot.objects.get()
    assert row.source == "GLOBAL_JOB" and row.source_ref == "abc" and "notification_groups" in row.payload


def test_snapshot_endpoint_404_then_returns_stored_report():
    client = APIClient()
    client.force_authenticate(get_user_model().objects.create_superuser(username="su", password="x"))
    assert client.get("/api/item-pivot/snapshot/").status_code == 404
    refresh_snapshot("", source="MANUAL")
    body = client.get("/api/item-pivot/snapshot/").json()
    assert body["source"] == "MANUAL" and "notification_groups" in body["report"]


def test_sion_batch_queues_snapshot_for_that_norm(monkeypatch, django_capture_on_commit_callbacks):
    sion = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="H"), norm_class="Z1", is_active=True)
    calls = []
    monkeypatch.setattr("apps.license.tasks.refresh_item_pivot_snapshot.delay", lambda *a: calls.append(a))
    from apps.core.models import CompanyModel
    from apps.license.models import LicenseDetailsModel
    from datetime import date
    lic = LicenseDetailsModel.objects.create(exporter=CompanyModel.objects.create(iec="9400000001", name="C"), license_number="S-1",
                                             license_date=date.today(), license_expiry_date=date.today())
    req = LicenseReplanRequest.objects.create(license=lic, scope=LicenseReplanRequest.SCOPE_SION, sion_id=sion.pk, reason="t")
    with django_capture_on_commit_callbacks(execute=True):
        _snapshot_after_sion_batch([req.pk])
    assert calls == [("Z1", "SION_REPLAN", "")]


def test_queue_failure_never_raises(monkeypatch, django_capture_on_commit_callbacks):
    monkeypatch.setattr("apps.license.tasks.refresh_item_pivot_snapshot.delay", lambda *a: 1 / 0)
    with django_capture_on_commit_callbacks(execute=True):
        schedule_snapshot("", source="MANUAL")
