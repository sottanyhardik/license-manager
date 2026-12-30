"""The licence's plan must follow allotment and BOE changes.

A licence with a real SION norm and planning rule is planned (100 units / 500
CIF), then allotments and Bill of Entry rows change. Each change must move the
persisted plan by exactly what was consumed, and removing the change must give
it back. Allotments replan inline; BOE changes queue a durable request that the
worker applies.
"""
from decimal import Decimal as D

import pytest

from apps.allotment.models import AllotmentItems
from apps.allotment.tests.test_e2e_allotment_to_item_report import _allocate, flow  # noqa: F401
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.models import HeadSIONNormsModel, SionNormClassModel
from apps.license.models import LicenseExportItemModel, LicenseItemPlan, LicenseReplanRequest, SionPlanningRule
from apps.license.tasks import replan_license_task

pytestmark = pytest.mark.django_db
PENDING = [LicenseReplanRequest.STATUS_PENDING, LicenseReplanRequest.STATUS_QUEUED, LicenseReplanRequest.STATUS_RETRY_PENDING]


def _plan(licence):
    lines = list(LicenseItemPlan.objects.filter(license=licence))
    assert len(lines) == 1, lines
    return lines[0].planned_quantity, lines[0].planned_cif_fc


def _run_worker(licence):
    """What the Celery worker does with the queued requests."""
    pending = LicenseReplanRequest.objects.filter(license=licence, status__in=PENDING)
    assert pending.exists(), "the change did not queue a replan"
    for request in pending:
        assert replan_license_task.run(request.pk)["status"] == LicenseReplanRequest.STATUS_SUCCEEDED


@pytest.fixture
def planned(flow):  # noqa: F811
    licence, item = flow["licence"], flow["item"]
    sion = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="E2E head"), norm_class="E2EN1")
    LicenseExportItemModel.objects.filter(license=licence).update(norm_class=sion)
    SionPlanningRule.objects.create(
        sion=sion, name="e2e rule", import_item=item.items.first(), priority=1,
        expression={"field": "HSN", "comparator": "CONTAINS", "value": "39021000"}, max_unit_price=D("5.00"),
    )
    LicenseItemPlan.objects.filter(license=licence).delete()
    # The fixture's mapping signal queued a request; the worker plans it.
    _run_worker(licence)
    assert _plan(licence) == (D("100.000"), D("500.00"))
    return flow


def test_plan_follows_allotment_changes(planned):
    licence = planned["licence"]
    _allocate(planned, "40", "200")
    assert _plan(licence) == (D("60.000"), D("300.00"))
    _allocate(planned, "20", "100")
    assert _plan(licence) == (D("40.000"), D("200.00"))

    row = AllotmentItems.objects.get(allotment=planned["allotment"])
    response = planned["api"].delete(f"/api/allotment-actions/{planned['allotment'].id}/delete-item/{row.id}/")
    assert response.status_code in (200, 204)
    assert _plan(licence) == (D("100.000"), D("500.00"))
    assert not LicenseReplanRequest.objects.filter(license=licence).exclude(status=LicenseReplanRequest.STATUS_SUCCEEDED).exists()


def test_plan_follows_boe_create_edit_and_delete(planned):
    licence, item = planned["licence"], planned["item"]

    boe_row = RowDetails.objects.create(
        bill_of_entry=BillOfEntryModel.objects.create(), sr_number=item, qty=D("10"), cif_fc=D("50"), cif_inr=D("50"),
    )
    assert _plan(licence) == (D("100.000"), D("500.00"))  # queued, not yet applied
    _run_worker(licence)
    assert _plan(licence) == (D("90.000"), D("450.00"))

    boe_row.qty, boe_row.cif_fc = D("25"), D("125")
    boe_row.save()
    _run_worker(licence)
    assert _plan(licence) == (D("75.000"), D("375.00"))

    boe_row.delete()
    _run_worker(licence)
    assert _plan(licence) == (D("100.000"), D("500.00"))
