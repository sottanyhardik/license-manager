"""The A3627 freeze data migration: seeds from the snapshot, is idempotent, LOCAL WINS on conflicts, and reverses."""
import importlib
import json

import pytest
from django.apps import apps as django_apps

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import ImportItemMappingApproval, ImportItemMappingApprovalVersion, SionPlanningRule

migration = importlib.import_module("apps.license.migrations.0090_freeze_a3627_planning_and_mapping")
pytestmark = pytest.mark.django_db
DATA = json.loads(migration.SNAPSHOT.read_text())


def run(fn):
    fn(django_apps, None)


def norm():
    head, _ = HeadSIONNormsModel.objects.get_or_create(name="Freeze Test Head")
    return SionNormClassModel.objects.get_or_create(norm_class="A3627", defaults={"head_norm": head, "is_active": True})[0]


def counts():
    return SionPlanningRule.objects.count(), ImportItemMappingApproval.objects.count(), ItemNameModel.objects.count()


def test_seeds_rules_masters_and_approvals_then_is_idempotent():
    norm()
    run(migration.forwards)
    assert SionPlanningRule.objects.filter(sion__norm_class="A3627").count() == len(DATA["rules"])
    assert ImportItemMappingApproval.objects.filter(source="MAPPING_WORKSPACE").count() == len(DATA["approvals"])
    first = counts()
    run(migration.forwards)
    assert counts() == first


def test_local_wins_on_conflict_and_reverse_restores_the_server_item():
    norm()
    run(migration.forwards)
    row = DATA["approvals"][0]
    approval = ImportItemMappingApproval.objects.get(key_hash=row["key_hash"], hsn_code=row["hsn_code"])
    frozen_item = approval.item_id
    other = ItemNameModel.objects.create(name="SERVER-ONLY ITEM")
    ImportItemMappingApproval.objects.filter(pk=approval.pk).update(item=other)
    rule = SionPlanningRule.objects.filter(sion__norm_class="A3627").first()
    SionPlanningRule.objects.filter(pk=rule.pk).update(priority=999)

    run(migration.forwards)
    approval.refresh_from_db()
    rule.refresh_from_db()
    assert approval.item_id == frozen_item and rule.priority != 999
    assert ImportItemMappingApprovalVersion.objects.filter(approval=approval, action="REVISE", previous_item_id=other.pk).exists()

    run(migration.backwards)
    approval.refresh_from_db()
    assert approval.item_id == other.pk


def test_noop_when_the_norm_does_not_exist():
    SionNormClassModel.objects.filter(norm_class="A3627").delete()
    before = counts()
    run(migration.forwards)
    assert counts() == before
