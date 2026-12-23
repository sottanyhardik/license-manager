"""STANDARD rules can carry a group (item + members); existing groups are listed per SION."""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.core.models import (
    HeadSIONNormsModel, ItemNameChildMembership, ItemNameModel, SionNormClassModel,
)


@pytest.fixture
def world(db):
    head = HeadSIONNormsModel.objects.create(name="std grp")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="SG1", is_active=True)
    parent = ItemNameModel.objects.create(name="SG CHEESE", sion_norm_class=sion)
    members = {n: ItemNameModel.objects.create(name=f"SG {n}") for n in ("CREAM", "BUTTER")}
    user = get_user_model().objects.create_user(username="std-grp-manager")
    user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
    client = APIClient()
    client.force_authenticate(user)
    return sion, parent, members, client


def _body(sion, parent, member_ids, **over):
    body = {
        "sion": sion.pk, "name": "SG CHEESE GROUP", "unit": "KG", "max_unit_price": "5.50", "is_active": True,
        "strategy": "STANDARD", "import_item": parent.pk, "unit_value_rows": [], "percentage_rows": [],
        "expression": {"operator": "AND", "conditions": [{"field": "HSN", "comparator": "CONTAINS", "value": "0406"}]},
        "group_members": member_ids,
    }
    body.update(over)
    return body


def _active(sion, parent):
    return set(ItemNameChildMembership.objects.filter(
        is_active=True, norm_parent__norm=sion, norm_parent__parent=parent).values_list("product__name", flat=True))


def test_standard_rule_group_is_saved_listed_and_reused(world):
    sion, parent, members, client = world
    r = client.post("/api/sion-planning-rules/", _body(sion, parent, [members["CREAM"].pk, members["BUTTER"].pk]), format="json")
    assert r.status_code == 201, r.data
    assert sorted(r.data["group_member_names"]) == ["SG BUTTER", "SG CREAM"]
    groups = client.get(f"/api/sion-planning-rules/item-groups/?sion={sion.pk}").data
    assert [g["name"] for g in groups] == ["SG CHEESE"]
    assert sorted(m["name"] for m in groups[0]["members"]) == ["SG BUTTER", "SG CREAM"]
    # edit retires a member (never deletes), no duplicate group
    u = client.put(f"/api/sion-planning-rules/{r.data['id']}/", _body(sion, parent, [members["CREAM"].pk]), format="json")
    assert u.status_code == 200, u.data
    assert _active(sion, parent) == {"SG CREAM"}
    assert ItemNameChildMembership.objects.filter(norm_parent__norm=sion).count() == 2


def test_member_cannot_be_the_rule_item_or_duplicated(world):
    sion, parent, members, client = world
    r = client.post("/api/sion-planning-rules/", _body(sion, parent, [parent.pk]), format="json")
    assert r.status_code == 400 and "group_members" in r.data
    r = client.post("/api/sion-planning-rules/", _body(sion, parent, [members["CREAM"].pk, members["CREAM"].pk]), format="json")
    assert r.status_code == 400 and "group_members" in r.data


def test_plain_standard_rule_has_no_group(world):
    sion, parent, _members, client = world
    body = _body(sion, parent, [])
    body.pop("group_members")
    r = client.post("/api/sion-planning-rules/", body, format="json")
    assert r.status_code == 201, r.data
    assert r.data["group_members"] == []
    assert not ItemNameChildMembership.objects.filter(norm_parent__norm=sion).exists()


def test_new_rule_with_an_existing_name_is_rejected_cleanly(world):
    sion, parent, _members, client = world
    body = _body(sion, parent, [])
    first = client.post("/api/sion-planning-rules/", body, format="json")
    assert first.status_code == 201, first.data
    second = client.post("/api/sion-planning-rules/", body, format="json")
    assert second.status_code == 400, second.data
    assert "already exists on this SION" in str(second.data)


def test_import_item_missing_from_norm_is_added_not_rejected(world):
    sion, _parent, members, client = world
    item = members["CREAM"]  # not linked to this SION
    assert not item.norms.filter(pk=sion.pk).exists()
    r = client.post("/api/sion-planning-rules/", _body(sion, item, []), format="json")
    assert r.status_code == 201, r.data
    assert item.norms.filter(pk=sion.pk).exists()
