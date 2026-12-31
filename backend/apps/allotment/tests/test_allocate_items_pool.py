"""D-D: with Is Restricted = Yes the shared %-condition pool caps allocation CIF."""
from decimal import Decimal

import pytest

from apps.allotment.models import AllotmentItems
from apps.allotment.tests.test_allotment_query_budgets import api, company, make_allotment, make_item  # noqa: F401
from apps.license.models import LicenseImportItemsModel

pytestmark = pytest.mark.django_db


def _pooled_item(company):
    """Licence credit 5000, so a 10% pool is 500."""
    item = make_item(company, qty="500.000", cif="5000.00")
    LicenseImportItemsModel.objects.filter(pk=item.pk).update(condition_type="10%")
    return LicenseImportItemsModel.objects.get(pk=item.pk)


def _allocate(api, allotment, item, qty, cif, **extra):
    return api.post(
        f"/api/allotment-actions/{allotment.id}/allocate-items/",
        {"allocations": [{"item_id": item.id, "qty": qty, "cif_fc": cif, **extra}]}, format="json",
    )


def test_pool_blocks_allocation_above_the_pool_when_restricted(api, company):
    item, allotment = _pooled_item(company), make_allotment(company, 0)
    response = _allocate(api, allotment, item, "60", "600", is_restricted="Yes")
    assert response.status_code == 400
    assert response.data["errors"][0]["code"] in ("ALLOTMENT_CIF_EXCEEDS_ACTUAL", "INSUFFICIENT_AVAILABLE_CIF")
    assert "500.00" in response.data["errors"][0]["error"]
    assert not AllotmentItems.objects.filter(allotment=allotment).exists()


def test_pool_is_not_applied_when_not_restricted(api, company):
    item, allotment = _pooled_item(company), make_allotment(company, 0)
    assert _allocate(api, allotment, item, "60", "600").status_code == 201


def test_pool_is_consumed_by_earlier_allocations(api, company):
    item, allotment = _pooled_item(company), make_allotment(company, 0)
    assert _allocate(api, allotment, item, "40", "400", is_restricted="Yes").status_code == 201
    assert _allocate(api, allotment, item, "20", "200", is_restricted="Yes").status_code == 400  # only 100 left
    assert _allocate(api, allotment, item, "10", "100", is_restricted="Yes").status_code == 201


def test_pool_does_not_affect_items_without_a_percentage_condition(api, company):
    item, allotment = make_item(company, qty="500.000", cif="5000.00"), make_allotment(company, 0)
    assert _allocate(api, allotment, item, "60", "600", is_restricted="Yes").status_code == 201
