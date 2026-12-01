from datetime import date

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, ProductIntelAuditEvent

PARENTS = "/api/masters/item-name-norm-memberships/"
CHILDREN = "/api/masters/item-name-child-memberships/"


@pytest.fixture
def client(db):
    user = get_user_model().objects.create_superuser("norm-membership-admin", password="password")
    client = APIClient()
    client.force_authenticate(user)
    return client


def add(api, url, **data):
    response = api.post(url, data, format="json")
    assert response.status_code == 201, response.data
    return response.data


def test_shared_product_is_independent_of_each_norm_membership(client):
    head = HeadSIONNormsModel.objects.create(name="Oils")
    e1 = SionNormClassModel.objects.create(norm_class="E1", head_norm=head)
    e5 = SionNormClassModel.objects.create(norm_class="E5", head_norm=head)
    name = ItemNameModel.objects.create(name="Oil")
    product = ItemNameModel.objects.create(name="Mustard Oil")
    root1 = add(client, PARENTS, norm=e1.pk, parent=name.pk)
    root2 = add(client, PARENTS, norm=e5.pk, parent=name.pk)
    independent_root = add(client, PARENTS, norm=e1.pk, parent=product.pk)
    child1 = add(client, CHILDREN, norm_parent=root1["id"], product=product.pk)
    child2 = add(client, CHILDREN, norm_parent=root2["id"], product=product.pk)

    response = client.get(f"{CHILDREN}?norm_parent={root1['id']}")
    assert [row["id"] for row in response.data["results"]] == [child1["id"]]
    assert client.post(CHILDREN, {"norm_parent": root1["id"], "product": product.pk}).status_code == 400
    assert client.post(CHILDREN, {"norm_parent": root1["id"], "product": name.pk}).status_code == 400
    assert client.patch(f"{CHILDREN}{child1['id']}/", {"norm_parent": root2["id"]}).status_code == 400
    assert client.patch(f"{CHILDREN}{child1['id']}/", {"is_active": False}, format="json").status_code == 400

    licence = LicenseDetailsModel.objects.create(
        license_number="NORM-MASTER-RETIRE", license_date=date.today(), license_expiry_date=date.today(),
    )
    source = LicenseImportItemsModel.objects.create(license=licence, confirmed_norm_parent_id=root1["id"])
    source.items.add(name)
    independent = LicenseImportItemsModel.objects.create(
        license=licence, confirmed_norm_parent_id=independent_root["id"], serial_number=2,
    )
    independent.items.add(product)
    plan = LicenseItemPlan.objects.create(
        import_item=source, item_name=product, norm_parent_id=root1["id"], child_membership_id=child1["id"],
        planned_quantity=20,
    )
    preview = client.get(f"{CHILDREN}{child1['id']}/retirement-preview/")
    assert preview.status_code == 200, preview.data
    assert preview.data["can_unmap"]
    assert not preview.data["can_map_to_parent"]
    assert preview.data["independent_mappings"] == preview.data["open_planning_rows"] == 1
    rejected = client.delete(
        f"{CHILDREN}{child1['id']}/",
        {"choice": "map_to_parent", "preview_token": preview.data["preview_token"]},
        format="json",
    )
    assert rejected.status_code == 400
    retire = client.delete(
        f"{CHILDREN}{child1['id']}/", {"choice": "unmap", "preview_token": preview.data["preview_token"]}, format="json",
    )
    assert retire.status_code == 204, retire.data
    assert not client.get(f"{CHILDREN}{child1['id']}/").data["is_active"]
    assert client.get(f"{CHILDREN}{child2['id']}/").data["is_active"]
    product.refresh_from_db()
    assert product.is_active and product.parent_id is None
    assert list(independent.items.values_list("pk", flat=True)) == [product.pk]
    plan.refresh_from_db()
    assert plan.planned_quantity == 20 and plan.child_membership_id == child1["id"]
    assert plan.allocation_provenance["item_name_review"]["choice"] == "unmap"
    assert ProductIntelAuditEvent.objects.filter(action="norm_child_membership_retired").exists()
