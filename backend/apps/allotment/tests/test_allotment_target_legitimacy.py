"""An allotment's planning target follows the BOE contract: explicit status, and a real conflict blocks."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from apps.allotment.serializers import AllotmentSerializer
from apps.allotment.tests.test_allotment_query_budgets import api, company, make_allotment  # noqa: F401
from apps.core.models import ItemNameModel

pytestmark = pytest.mark.django_db
RESOLVE = "apps.license.services.planning_actual_target_mapping.resolve_targets_for_source"


def _patch(allotment, target, **extra):
    s = AllotmentSerializer(allotment, data={"planning_target_item": target.pk} | extra, partial=True)
    return s, s.is_valid()


def test_chosen_target_is_mapped_explicit(company):
    allotment, target = make_allotment(company, 1), ItemNameModel.objects.create(name="ALLOT TARGET")
    with patch(RESOLVE, return_value=SimpleNamespace(target_ids=set())):  # no configured targets -> "Not verified", allowed
        s, ok = _patch(allotment, target)
        assert ok, s.errors
        s.save()
    allotment.refresh_from_db()
    assert (allotment.planning_mapping_status, allotment.planning_mapping_source) == ("MAPPED_EXPLICIT", "USER_SELECTED")


def test_conflicting_target_is_rejected(company):
    allotment = make_allotment(company, 1)
    target, other = ItemNameModel.objects.create(name="BAD"), ItemNameModel.objects.create(name="GOOD")
    with patch(RESOLVE, return_value=SimpleNamespace(target_ids={other.pk})):
        s, ok = _patch(allotment, target)
    assert not ok and "planning_target_item" in s.errors


def test_client_cannot_spoof_mapping_status(company):
    allotment, target = make_allotment(company, 1), ItemNameModel.objects.create(name="SPOOF")
    with patch(RESOLVE, return_value=SimpleNamespace(target_ids=set())):
        s, ok = _patch(allotment, target, planning_mapping_status="MAPPED_DETERMINISTIC", planning_mapping_source="X")
        assert ok, s.errors
        s.save()
    allotment.refresh_from_db()
    assert (allotment.planning_mapping_status, allotment.planning_mapping_source) == ("MAPPED_EXPLICIT", "USER_SELECTED")
