import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import ActivityLog
from apps.license.models import PivotCategoryRule

pytestmark = pytest.mark.django_db


def _client(superuser=True):
    make = User.objects.create_superuser if superuser else User.objects.create_user
    u = make(username=f"s{superuser}", email=f"s{superuser}@example.com", password="RoleP@ssw0rd123")
    c = APIClient()
    c.force_authenticate(u)
    return c


def test_list_shape_and_bad_kind():
    c = _client()
    r = c.get(reverse("license:sion-rules-list"), {"kind": "pivot"})
    assert r.status_code == 200 and r.data["count"] == len(r.data["results"]) > 0
    assert r.data["results"][0]["kind"] == "pivot"
    assert c.get(reverse("license:sion-rules-list"), {"kind": "x"}).status_code == 400


def test_explain_validation_and_ok():
    c = _client()
    url = reverse("license:sion-rules-explain")
    assert c.post(url, {}, format="json").status_code == 400
    assert c.post(url, {"norm": "E1", "quantity": "1.2345"}, format="json").status_code == 400
    r = c.post(url, {"norm": "E132", "hs_code": "15132110", "quantity": "100.000", "cif": "550.00"}, format="json")
    assert r.status_code == 200 and set(r.data) == {"planning", "pivot", "split_preview"}


def test_anonymous_rejected():
    assert APIClient().get(reverse("license:sion-rules-list")).status_code in (401, 403)


def test_pivot_rule_writes_are_audited():
    c = _client()
    body = {"norm_scope": "ZZ9", "stage": 1, "priority": 10, "category": "X", "condition": {"op": "always"}}
    r = c.post(reverse("license:pivot-category-rules-list"), body, format="json")
    assert r.status_code == 201, r.data
    rid = r.data["id"]
    c.patch(reverse("license:pivot-category-rules-detail", args=[rid]), {"category": "Y"}, format="json")
    c.delete(reverse("license:pivot-category-rules-detail", args=[rid]))
    ev = list(ActivityLog.objects.filter(module="PIVOT_RULE").values_list("description", flat=True))
    assert {"RULE_CREATED", "RULE_UPDATED", "RULE_DELETED"} <= set(ev)
    assert not PivotCategoryRule.objects.filter(pk=rid).exists()


def test_viewer_can_explain_but_not_no_role_user():
    def client(name, group=None):
        u = User.objects.create_user(username=name, email=f"{name}@example.com", password="RoleP@ssw0rd123")
        if group:
            u.groups.add(Group.objects.get_or_create(name=group)[0])
        c = APIClient()
        c.force_authenticate(u)
        return c

    url = reverse("license:sion-rules-explain")
    body = {"norm": "E132", "quantity": "100.000"}
    assert client("viewer", "LICENSE_VIEWER").post(url, body, format="json").status_code == 200
    assert client("norole").post(url, body, format="json").status_code == 403


def test_reorder_is_audited_with_old_and_new_order():
    c = _client()
    make = lambda p: c.post(reverse("license:pivot-category-rules-list"), {
        "norm_scope": "ZZ8", "stage": 1, "priority": p, "category": f"C{p}", "condition": {"op": "always"}}, format="json").data["id"]
    a, b = make(10), make(20)
    r = c.post(reverse("license:pivot-category-rules-reorder"), {"norm_scope": "ZZ8", "stage": 1, "ids": [b, a]}, format="json")
    assert r.status_code == 200
    row = ActivityLog.objects.filter(module="PIVOT_RULE", description="RULES_REORDERED").latest("id")
    assert row.extra["before"]["ids"] == [a, b] and row.extra["after"]["ids"] == [b, a]
