import importlib

import pytest
from django.apps import apps as django_apps

from apps.core.models import HeadSIONNormsModel, SionNormClassModel
from apps.license.models import SionPlanningRule
from apps.license.services.sion_rule_engine import validate_expression

pytestmark = pytest.mark.django_db
migration = importlib.import_module("apps.license.migrations.0064_e126_glass_bottle_sanitation_rules")


def test_adds_rules_once_and_reverses():
    head = HeadSIONNormsModel.objects.create(name="E126 head")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="E126", is_active=True)
    for _ in range(2):  # idempotent
        migration.forwards(django_apps, None)
    rules = {r.name: r for r in SionPlanningRule.objects.filter(sion=sion)}
    assert set(rules) == {"GLASS BOTTLE", "SANITATION"}
    assert all(r.max_unit_price == 0 and r.unit == "kg" and r.is_active for r in rules.values())
    assert rules["GLASS BOTTLE"].import_item.norms.filter(pk=sion.pk).exists()
    for r in rules.values():
        validate_expression(r.expression)
    migration.backwards(django_apps, None)
    assert not SionPlanningRule.objects.filter(sion=sion).exists()
