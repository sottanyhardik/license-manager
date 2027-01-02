"""Editing a planning rule must persist every editable field the form sends (the update view copies fields by name)."""
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import SionPlanningRule

pytestmark = pytest.mark.django_db


def test_rule_level_cif_restriction_is_saved_on_edit():
    sion = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="RU head"), norm_class="RU1", is_active=True)
    item = ItemNameModel.objects.get_or_create(name="RU ITEM")[0]
    rule = SionPlanningRule.objects.create(
        sion=sion, name="RU", unit="kg", max_unit_price=Decimal("1"), priority=1, strategy="STANDARD", import_item=item,
        expression={"field": "HSN", "comparator": "STARTS_WITH", "value": "1"},
    )
    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username="ru", email="ru@example.com", password="x"))

    response = api.patch(f"/api/sion-planning-rules/{rule.pk}/", {"cif_restriction_percentage": "5"}, format="json")

    assert response.status_code == 200, response.content
    rule.refresh_from_db()
    assert rule.cif_restriction_percentage == Decimal("5")
    assert Decimal(response.json()["cif_restriction_percentage"]) == Decimal("5")
