"""P3a: the confidence bands are defined once and exposed to the UI (owner spec 2026-11-19: 95+ bulk-eligible, 80-94 review, <80 separate)."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.license.services import product_matching as pm
from apps.license.tests.test_item_pivot_intelligence import IntelligenceFixture


def _band_at(confidence):
    return pm._band({"confidence": confidence, "conflicts": [], "suggestion": {"item_id": 1}})["band"]


@pytest.mark.parametrize("confidence", [100, 95, 94, 90, 89, 80, 79, 0])
def test_policy_agrees_with_the_band_function_at_every_boundary(confidence):
    policy = {b["band"]: b for b in pm.band_policy()["bands"]}
    expected = next(b["band"] for b in pm.band_policy()["bands"] if b["min"] <= confidence <= b["max"])
    assert _band_at(confidence) == expected and expected in policy


def test_policy_is_derived_from_the_constants_not_hardcoded():
    policy = pm.band_policy()
    assert policy["bulk_min"] == pm.HIGH == 95 and policy["review_min"] == pm.REVIEW == 80
    ranges = {b["band"]: (b["min"], b["max"]) for b in policy["bands"]}
    assert ranges == {"HIGH": (95, 100), "STRONG": (90, 94), "REVIEW": (80, 89), "UNCLASSIFIED": (0, 79)}


def test_conflicts_block_regardless_of_confidence():
    assert pm.band_policy()["conflict_blocks_approval"] is True
    assert pm._band({"confidence": 100, "conflicts": ["x"], "suggestion": {"item_id": 1}})["band"] == "CONFLICT"


class BandPolicyApiTests(IntelligenceFixture):
    def test_matching_listing_includes_the_policy(self):
        viewer = get_user_model().objects.create_user(username="bp_viewer")
        viewer.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
        client = APIClient()
        client.force_authenticate(viewer)
        res = client.get("/api/item-pivot/matching/", {"sion_norm": "PI1", "min_balance": -1000000000, "license_status": "all"})
        assert res.status_code == 200 and res.data["band_policy"] == pm.band_policy()
