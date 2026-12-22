"""Data step of migration 0087: collapse planning-rule versions to one row per rule.

Runs against the test DB: schema is rolled back to 0086 (where ``version`` still
exists), rows are seeded with historical models, the real ``collapse_rule_versions``
is called, then the schema is migrated forward again.
"""
import importlib
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from apps.core.models import (
    CompanyModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel,
)
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel

MIG = importlib.import_module("apps.license.migrations.0087_remove_planning_versions")
BEFORE = ("license", "0086_e132_rule80_group1_pool")


class Collapse0087Tests(TransactionTestCase):
    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor

    def _forward(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def _seed_real(self):
        head = HeadSIONNormsModel.objects.create(name="M87")
        self.sion_id = SionNormClassModel.objects.create(head_norm=head, norm_class="M87", is_active=True).pk
        self.item_id = ItemNameModel.objects.create(name="M87 ITEM", sion_norm_class_id=self.sion_id).pk
        company = CompanyModel.objects.create(iec="M870000001", name="M87 Co")
        lic = LicenseDetailsModel.objects.create(
            exporter=company, license_number="M87-001",
            license_date=date.today(), license_expiry_date=date.today() + timedelta(days=30),
        )
        self.license_id = lic.pk
        self.import_id = LicenseImportItemsModel.objects.create(
            license=lic, serial_number=1, unit="KG", quantity=Decimal("1.000"),
            available_quantity=Decimal("1.000"),
        ).pk

    def _rule(self, apps, name, key, version, active, priority=1):
        return apps.get_model("license", "SionPlanningRule").objects.create(
            sion_id=self.sion_id, name=name, stable_key=key, version=version,
            is_active=active, unit="KG", max_unit_price=Decimal("1.00"), priority=priority, expression={},
        )

    def test_collapse_keeps_active_repoints_and_cascades_then_detects_collision(self):
        self._seed_real()
        try:
            apps = self._migrate([BEFORE]).loader.project_state([BEFORE]).apps
            Rule = apps.get_model("license", "SionPlanningRule")
            Row = apps.get_model("license", "SionPlanningPercentageRow")
            v1, v2, v3 = (
                self._rule(apps, "R", "M87:RULE:1", n, n == 3) for n in (1, 2, 3)
            )
            for rule in (v1, v3):
                Row.objects.create(rule=rule, import_item_id=self.item_id,
                                   percentage=Decimal("100.00"), unit_price=Decimal("1.00"))
            plan = apps.get_model("license", "LicenseItemPlan").objects.create(
                license_id=self.license_id, import_item_id=self.import_id, planning_rule=v1,
            )
            profile = apps.get_model("license", "SionPlanningProfile").objects.create(
                sion_id=self.sion_id, stable_key="M87:PROFILE",
            )
            mapping = apps.get_model("license", "SionPlanningOutputMapping").objects.create(
                profile=profile, stable_key="M87:MAP", source_rule=v2, unit="KG",
            )

            MIG.collapse_rule_versions(apps, None)

            assert list(Rule.objects.values_list("pk", flat=True)) == [v3.pk]
            plan.refresh_from_db()
            mapping.refresh_from_db()
            assert plan.planning_rule_id == v3.pk
            assert mapping.source_rule_id == v3.pk
            assert list(Row.objects.values_list("rule_id", flat=True)) == [v3.pk]

            # Two distinct keepers sharing (sion, name) cannot satisfy the new unique.
            self._rule(apps, "Clash", "M87:CLASH:1", 1, True, 2)
            self._rule(apps, "Clash", "M87:CLASH:2", 2, True, 3)
            with pytest.raises(RuntimeError, match="collide"):
                MIG.collapse_rule_versions(apps, None)
            Rule.objects.filter(name="Clash", stable_key="M87:CLASH:2").delete()
        finally:
            self._forward()
        from apps.license.models import SionPlanningRule
        assert not hasattr(SionPlanningRule, "effective_on")
        assert set(SionPlanningRule.objects.values_list("name", flat=True)) == {"R", "Clash"}
