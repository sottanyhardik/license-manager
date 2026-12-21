"""E132 Group 1 shared pool: children consume the parent's planning row on E132 only."""
import importlib
from decimal import Decimal

import pytest
from django.apps import apps as django_apps
from django.test import TestCase

from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin
from apps.core.models import (
    HeadSIONNormsModel, ItemNameChildMembership, ItemNameModel, ItemNameNormMembership, SionNormClassModel,
)
from apps.license.models import LicenseExportItemModel
from apps.license.services.group_pool_targets import group_parent_map
from apps.license.services.planning_usage_reconciliation import aggregate_license_usage

CORE_0023 = importlib.import_module("apps.core.migrations.0023_e132_group1_item_memberships")


class GroupPoolTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        head, _ = HeadSIONNormsModel.objects.get_or_create(name="pool head")
        self.e132, _ = SionNormClassModel.objects.get_or_create(norm_class="E132", defaults={"head_norm": head, "is_active": True})
        self.e5, _ = SionNormClassModel.objects.get_or_create(norm_class="E5", defaults={"head_norm": head, "is_active": True})
        self.cheese, _ = ItemNameModel.objects.get_or_create(name="CHEESE")
        CORE_0023.forwards(django_apps, None)
        self.sun = ItemNameModel.objects.get(name="SUNFLOWER OIL")
        self.company = self.make_company()

    def _licence(self, norm):
        lic = self.make_license(self.company)
        LicenseExportItemModel.objects.create(license=lic, norm_class=norm, cif_fc=Decimal("1000"))
        return lic

    def test_migration_creates_items_without_norm_and_is_idempotent(self):
        CORE_0023.forwards(django_apps, None)
        for name in ("CREAM", "BUTTER", "SUNFLOWER OIL", "CANOLA OIL", "RAPESEED OIL"):
            item = ItemNameModel.objects.get(name=name)
            self.assertIsNone(item.sion_norm_class_id)
        self.assertEqual(ItemNameChildMembership.objects.count(), 5)
        self.assertEqual(ItemNameNormMembership.objects.filter(norm=self.e132, parent=self.cheese).count(), 1)

    def test_migration_reverse_removes_only_the_memberships(self):
        CORE_0023.backwards(django_apps, None)
        self.assertEqual(ItemNameChildMembership.objects.count(), 0)
        self.assertTrue(ItemNameModel.objects.filter(name="CANOLA OIL").exists())

    def test_children_resolve_to_parent_on_e132_only(self):
        self.assertEqual(group_parent_map(self._licence(self.e132).pk), {
            ItemNameModel.objects.get(name=n).pk: self.cheese.pk for n in ("CREAM", "BUTTER", "SUNFLOWER OIL", "CANOLA OIL", "RAPESEED OIL")})
        self.assertEqual(group_parent_map(self._licence(self.e5).pk), {})

    def test_boe_usage_of_a_child_counts_against_the_parent_row_and_totals_are_preserved(self):
        lic = self._licence(self.e132)
        item = self.make_item(lic, 1)
        boe = self.make_boe(self.company)
        boe.planning_target_item = self.sun
        boe.planning_mapping_status, boe.planning_mapping_source = "MAPPED_DETERMINISTIC", "PRODUCT_NAME"
        boe.save()
        self.make_debit_row(boe, item, cif_fc=Decimal("300.00"), qty=Decimal("50.000"))

        pooled = aggregate_license_usage(lic.pk)["legacy_mapped"]
        raw = aggregate_license_usage(lic.pk, resolve_groups=False)["legacy_mapped"]
        self.assertEqual(set(pooled), {(item.pk, self.cheese.pk)})
        self.assertEqual(set(raw), {(item.pk, self.sun.pk)})
        self.assertEqual(pooled[(item.pk, self.cheese.pk)]["boe_used_quantity"], raw[(item.pk, self.sun.pk)]["boe_used_quantity"])
        self.assertEqual(pooled[(item.pk, self.cheese.pk)]["boe_used_cif"], Decimal("300.00"))

    def test_other_norm_is_unchanged(self):
        lic = self._licence(self.e5)
        item = self.make_item(lic, 1)
        boe = self.make_boe(self.company)
        boe.planning_target_item = self.sun
        boe.planning_mapping_status = "MAPPED_DETERMINISTIC"
        boe.save()
        self.make_debit_row(boe, item, cif_fc=Decimal("10.00"))
        self.assertEqual(set(aggregate_license_usage(lic.pk)["legacy_mapped"]), {(item.pk, self.sun.pk)})

    def test_child_with_its_own_active_plan_row_is_not_rekeyed(self):
        from apps.license.models import LicenseItemPlan
        lic = self._licence(self.e132)
        item = self.make_item(lic, 1)
        LicenseItemPlan.objects.create(license=lic, import_item=item, item_name=self.sun, planned_quantity=Decimal("100"),
                                       unit_price=Decimal("1"), planned_cif_fc=Decimal("100"))
        self.assertNotIn(self.sun.pk, group_parent_map(lic.pk))
