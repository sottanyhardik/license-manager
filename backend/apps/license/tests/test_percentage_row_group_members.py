"""A percentage row's "Group members" create the shared pool (child memberships) for that row's item."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.core.models import (
    HeadSIONNormsModel, ItemNameChildMembership, ItemNameModel, ItemNameNormMembership, SionNormClassModel,
)
from apps.license.models import SionPlanningRule


@pytest.fixture
def world(db):
    head = HeadSIONNormsModel.objects.create(name="grp members")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="GM1", is_active=True)
    items = {n: ItemNameModel.objects.create(name=f"GM {n}", sion_norm_class=sion) for n in ("CHEESE", "PKO")}
    members = {n: ItemNameModel.objects.create(name=f"GM {n}") for n in ("CREAM", "BUTTER", "RAPESEED")}
    user = get_user_model().objects.create_user(username="grp-manager")
    user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
    client = APIClient()
    client.force_authenticate(user)
    return sion, items, members, client


def _payload(sion, items, member_ids, **over):
    body = {
        "sion": sion.pk, "name": "GM SPLIT", "unit": "KG", "max_unit_price": "5.50", "is_active": True,
        "strategy": "SPLIT_BY_PERCENT", "import_item": None, "unit_value_rows": [],
        "expression": {"operator": "AND", "conditions": [{"field": "HSN", "comparator": "CONTAINS", "value": "0406"}]},
        "percentage_rows": [
            {"import_item": items["CHEESE"].pk, "percentage": "60.00", "unit_price": "5.50", "group_members": member_ids},
            {"import_item": items["PKO"].pk, "percentage": "40.00", "unit_price": "1.80"},
        ],
    }
    body.update(over)
    return body


def _active_children(sion, parent):
    return set(ItemNameChildMembership.objects.filter(
        is_active=True, norm_parent__norm=sion, norm_parent__parent=parent).values_list("product__name", flat=True))


def test_members_create_the_group_and_are_returned(world):
    sion, items, members, client = world
    response = client.post("/api/sion-planning-rules/", _payload(sion, items, [members["CREAM"].pk, members["BUTTER"].pk]), format="json")
    assert response.status_code == 201, response.data
    assert _active_children(sion, items["CHEESE"]) == {"GM CREAM", "GM BUTTER"}
    row = next(r for r in response.data["percentage_rows"] if r["import_item"] == items["CHEESE"].pk)
    assert sorted(row["group_member_names"]) == ["GM BUTTER", "GM CREAM"]
    assert not ItemNameNormMembership.objects.filter(norm=sion, parent=items["PKO"]).exists()


def test_edit_adds_and_retires_members_without_deleting(world):
    sion, items, members, client = world
    created = client.post("/api/sion-planning-rules/", _payload(sion, items, [members["CREAM"].pk, members["BUTTER"].pk]), format="json").data
    response = client.put(f"/api/sion-planning-rules/{created['id']}/", _payload(sion, items, [members["BUTTER"].pk, members["RAPESEED"].pk]), format="json")
    assert response.status_code == 200, response.data
    assert _active_children(sion, items["CHEESE"]) == {"GM BUTTER", "GM RAPESEED"}
    assert ItemNameChildMembership.objects.filter(product=members["CREAM"], is_active=False).count() == 1


def test_member_cannot_be_a_row_item_or_in_two_groups(world):
    sion, items, members, client = world
    bad = client.post("/api/sion-planning-rules/", _payload(sion, items, [items["PKO"].pk]), format="json")
    assert bad.status_code == 400
    both = _payload(sion, items, [members["CREAM"].pk])
    both["percentage_rows"][1]["group_members"] = [members["CREAM"].pk]
    assert client.post("/api/sion-planning-rules/", both, format="json").status_code == 400
    assert not ItemNameChildMembership.objects.exists()
