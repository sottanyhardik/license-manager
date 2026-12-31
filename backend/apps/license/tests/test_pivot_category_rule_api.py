import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.license.models import PivotCategoryRule

pytestmark = pytest.mark.django_db

LIST = "license:pivot-category-rules-list"
DETAIL = "license:pivot-category-rules-detail"


def _client(role=None, superuser=False):
    make = User.objects.create_superuser if superuser else User.objects.create_user
    user = make(username=f"u-{role}-{superuser}", email=f"{role}{superuser}@example.com", password="RoleP@ssw0rd123")
    if role:
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def admin():
    return _client(superuser=True)


def _payload(**kw):
    return {"norm_scope": "e1", "priority": 5, "category": "salt  mix", "key": "T.SALT",
            "condition": {"op": "hsn_prefix", "value": ["2501"]}, **kw}


def test_list_returns_every_seeded_rule_unpaginated(admin):
    body = admin.get(reverse(LIST)).json()
    assert isinstance(body, list) and len(body) == PivotCategoryRule.objects.count()
    assert admin.get(reverse(LIST), {"norm_scope": "C969"}).json()[0]["norm_scope"] == "C969"


def test_create_normalises_and_records_the_author(admin):
    response = admin.post(reverse(LIST), _payload(), format="json")
    assert response.status_code == 201, response.content
    rule = PivotCategoryRule.objects.get(pk=response.json()["id"])
    assert (rule.norm_scope, rule.category) == ("E1", "SALT MIX")
    assert rule.created_by is not None and rule.modified_by is not None


@pytest.mark.parametrize("override, field", [
    ({"condition": {"op": "nope", "value": ["x"]}}, "condition"),
    ({"condition": {"op": "phrase_regex", "value": ["("]}}, "condition"),
    ({"category": ""}, "category"),
    ({"multi_signals": [{"op": "hsn_prefix", "value": []}]}, "multi_signals"),
])
def test_invalid_rules_are_rejected(admin, override, field):
    response = admin.post(reverse(LIST), _payload(**override), format="json")
    assert response.status_code == 400 and field in response.json()


def test_ambiguous_rule_needs_no_category(admin):
    response = admin.post(reverse(LIST), _payload(category="", outcome="AMBIGUOUS"), format="json")
    assert response.status_code == 201


def test_patch_changes_classification_and_delete_removes_the_rule(admin):
    rule = PivotCategoryRule.objects.get(norm_scope="", category="PKO")
    assert admin.patch(reverse(DETAIL, args=[rule.pk]), {"category": "COCONUT"}, format="json").status_code == 200
    test = lambda: admin.post(reverse("license:pivot-category-rules-test"),
                              {"hs_code": "15131100", "description": "coconut oil", "norm": "E5"}, format="json").json()
    assert test()["category"] == "COCONUT"
    assert admin.delete(reverse(DETAIL, args=[rule.pk])).status_code == 204
    assert test()["category"] is None


def test_test_endpoint_names_the_deciding_rule(admin):
    body = admin.post(reverse("license:pivot-category-rules-test"),
                      {"hs_code": "7607", "description": "aluminium foil", "norm": "A3627"}, format="json").json()
    assert body["category"] == "ALUMINIUM FOIL"
    assert body["scope"] == "A3627" and body["rule_key"] == "A3627.ALUMINIUM_FOIL_7607"


def test_test_endpoint_reports_ambiguous_lines(admin):
    body = admin.post(reverse("license:pivot-category-rules-test"),
                      {"hs_code": "32061110", "description": "", "norm": "A3627"}, format="json").json()
    assert body["category"] is None and body["status"] == "AMBIGUOUS"


def test_meta_lists_the_condition_vocabulary(admin):
    body = admin.get(reverse("license:pivot-category-rules-meta")).json()
    assert {"hsn_prefix", "text_any", "always"} <= {o["op"] for o in body["condition_ops"]}
    assert "C969" in body["norm_scopes"] and body["fingerprint"]


def test_viewer_can_read_but_not_write():
    viewer = _client("LICENSE_VIEWER")
    assert viewer.get(reverse(LIST)).status_code == 200
    assert viewer.post(reverse(LIST), _payload(), format="json").status_code == 403
    assert _client("NO_ROLE").get(reverse(LIST)).status_code == 403


def test_anonymous_is_rejected():
    assert APIClient().get(reverse(LIST)).status_code in (401, 403)


# --- column order API ---------------------------------------------------------------------

COLUMNS = "license:pivot-column-orders-list"


def test_column_orders_are_listed_in_block_order(admin):
    body = admin.get(reverse(COLUMNS)).json()
    assert [r["norm_scope"] for r in body] == ["A3627", "E1", "E126", "E132", "C969"]


def test_reordering_columns_through_the_api_changes_the_sort_key(admin):
    from apps.license.services.product_classification import pivot_category_sort_key

    row = next(r for r in admin.get(reverse(COLUMNS)).json() if r["norm_scope"] == "E126")
    reordered = list(reversed(row["categories"]))
    assert admin.patch(reverse("license:pivot-column-orders-detail", args=[row["id"]]),
                       {"categories": reordered}, format="json").status_code == 200
    assert sorted(reordered, key=lambda n: pivot_category_sort_key(n, "E126")) == reordered


@pytest.mark.parametrize("categories", [["PKO", "pko"], ["PKO", " "], "PKO"])
def test_invalid_column_lists_are_rejected(admin, categories):
    response = admin.post(reverse(COLUMNS), {"norm_scope": "E5", "categories": categories}, format="json")
    assert response.status_code == 400 and "categories" in response.json()


def test_a_new_norm_can_get_its_own_order_and_viewers_cannot_write(admin):
    assert admin.post(reverse(COLUMNS), {"norm_scope": "e5", "position": 50, "categories": ["pp", "PKO"]}, format="json").status_code == 201
    viewer = _client("LICENSE_VIEWER")
    assert viewer.get(reverse(COLUMNS)).status_code == 200
    assert viewer.post(reverse(COLUMNS), {"norm_scope": "E9", "categories": []}, format="json").status_code == 403
