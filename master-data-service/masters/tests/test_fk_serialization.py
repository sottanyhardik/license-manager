"""The master serializers must express inter-master FKs as the parent's NATURAL
KEY (not the raw integer id), because ids diverge across servers (ADR-001
Decision 2). This is what lets a consumer mirror resolve FKs locally without a
duplicate. These tests lock that contract in on read AND write."""

import pytest
from rest_framework.test import APIClient

from masters.models import HeadSIONNorm, ItemName, SIONExport, SIONNormClass

WRITE = "t-write"


@pytest.fixture(autouse=True)
def _tokens(settings):
    settings.MDS_SERVICE_TOKENS = {WRITE: "write"}


@pytest.fixture
def api():
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {WRITE}")
    return c


@pytest.fixture
def norm(db):
    head = HeadSIONNorm.objects.create(name="Textiles")
    return SIONNormClass.objects.create(head_norm=head, norm_class="E1", is_active=True)


@pytest.mark.django_db
def test_item_name_hierarchy_natural_key_round_trip(api):
    parent = ItemName.objects.create(name="Vegetable oils")
    url = "/api/v1/item-names/"
    response = api.post(f"{url}bulk_upsert/", [{"name": "Olive oil", "parent": parent.name}], format="json")
    assert response.status_code == 200, response.data
    child = ItemName.objects.get(name="Olive oil")
    assert child.parent_id == parent.pk
    assert api.get(f"{url}{child.pk}/").data["parent"] == parent.name
    assert api.post(url, {"name": " OLIVE   OIL", "parent": parent.name}, format="json").status_code == 400
    assert api.post(url, {"name": "Nested product", "parent": child.name}, format="json").status_code == 400
    assert api.patch(f"{url}{child.pk}/", {"parent": None}, format="json").status_code == 400
    assert api.post(f"{url}delete_by_key/", {"name": parent.name}, format="json").status_code == 400


@pytest.mark.django_db
def test_fk_serialized_as_parent_natural_key(api, norm):
    exp = SIONExport.objects.create(norm_class=norm, description="cloth")
    r = api.get(f"/api/v1/sion-exports/?updated_since=1970-01-01T00:00:00Z")
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["uid"] == str(exp.uid))
    # norm_class rendered as the natural key "E1", not the integer id.
    assert row["norm_class"] == "E1"


@pytest.mark.django_db
def test_bulk_upsert_resolves_fk_by_natural_key(api, norm):
    r = api.post(
        "/api/v1/sion-exports/bulk_upsert/",
        [{"uid": "11111111-1111-5111-8111-111111111111", "norm_class": "E1", "description": "yarn"}],
        format="json",
    )
    assert r.status_code == 200, r.data
    assert r.data == {"created": 1, "updated": 0}
    exp = SIONExport.objects.get(uid="11111111-1111-5111-8111-111111111111")
    assert exp.norm_class_id == norm.id  # linked to the right local parent
