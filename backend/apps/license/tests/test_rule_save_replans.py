"""Saving a SION planning rule queues a (coalesced) replan for that SION's live licences only."""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.core.models import CompanyModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseReplanRequest, SionPlanningRule,
)

pytestmark = pytest.mark.django_db


def _licence(number, sion, expiry_days):
    lic = LicenseDetailsModel.objects.create(
        license_number=number, license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=expiry_days),
        exporter=CompanyModel.objects.create(iec=number.zfill(10)[-10:], name=number),
    )
    LicenseExportItemModel.objects.create(license=lic, norm_class=sion, cif_fc=Decimal("100"))
    return lic


def test_rule_edit_queues_replan_for_live_licences_of_that_sion_only(django_capture_on_commit_callbacks):
    sion = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="RS head"), norm_class="RS1", is_active=True)
    other = SionNormClassModel.objects.create(head_norm=sion.head_norm, norm_class="RS2", is_active=True)
    live, expired, _elsewhere = _licence("1111111111", sion, 90), _licence("2222222222", sion, -5), _licence("3333333333", other, 90)
    item = ItemNameModel.objects.get_or_create(name="RS ITEM")[0]
    rule = SionPlanningRule.objects.create(
        sion=sion, name="RS", unit="kg", max_unit_price=Decimal("1"), priority=1, strategy="STANDARD", import_item=item,
        expression={"field": "HSN", "comparator": "STARTS_WITH", "value": "1"},
    )
    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username="rs", email="rs@example.com", password="x"))

    with mock.patch("apps.license.tasks.replan_sion_batch.delay") as delay, django_capture_on_commit_callbacks(execute=True):
        for _ in range(2):  # a second save must coalesce, not add a request
            assert api.patch(f"/api/sion-planning-rules/{rule.pk}/", {"name": "RS2"}, format="json").status_code == 200

    queued = LicenseReplanRequest.objects.filter(source_model="license.SionPlanningRule")
    assert list(queued.values_list("license_id", flat=True)) == [live.pk]  # other SION / expired untouched; 2nd save coalesced
    assert queued.get().trigger_count >= 1 and delay.called
