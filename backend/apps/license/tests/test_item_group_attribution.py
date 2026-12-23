from contextlib import nullcontext
from decimal import Decimal
from functools import partial
from io import StringIO
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import TestCase

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.services.boe_service import save_boe_with_rows
from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin
from apps.core.models import (
    HeadSIONNormsModel, ItemNameChildMembership, ItemNameModel, ItemNameNormMembership, SionNormClassModel,
)
from apps.license.models import ImportItemMappingApproval, LicenseExportItemModel, LicenseItemPlan
from apps.license.services.item_group_attribution import Attribution, load_attributions, load_parent_ids
from apps.license.services.product_intelligence.import_item_approval import exact_hash
from apps.reconciliation.models import BOEAllotmentAllocation


class MDSFailure(Exception):
    pass


class MDSRejection(MDSFailure):
    status_code = 409
    body = {"name": ["This name is already managed centrally."]}


class ItemGroupAttributionTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.licence = self.make_license(self.company)
        self.item = self.make_item(self.licence)
        self.parent = ItemNameModel.objects.create(name="Parent")
        self.item.items.add(self.parent)
        self.child = ItemNameModel.objects.create(name="Existing Product", parent=self.parent)

    def _boe(self, product):
        boe = self.make_boe(self.company)
        boe.product_name = product
        boe.save(update_fields=["product_name"])
        return boe

    def _resolve(self, boe_rows=(), allotment_rows=()):
        source_ids = {row.sr_number_id for row in boe_rows} | {row.item_id for row in allotment_rows}
        sources = type(self.item).objects.filter(pk__in=source_ids).select_related("hs_code")
        return load_attributions(boe_rows, allotment_rows, load_parent_ids(sources))

    def test_save_creates_one_unplanned_child_and_preserves_debit_and_original_description(self):
        boe = self._boe("  New Product  ")
        row = self.make_debit_row(boe, self.item, Decimal("12.75"), Decimal("3.006"))

        for _ in range(2):
            save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        boe.refresh_from_db()
        self.assertEqual(boe.product_name, "  New Product  ")
        self.assertEqual(row.sr_number_id, self.item.pk)
        self.assertEqual((row.cif_fc, row.qty), (Decimal("12.75"), Decimal("3.006")))
        self.assertEqual(row.attributed_sub_item.parent_id, self.parent.pk)
        self.assertEqual(row.attributed_sub_item.name, "New Product")
        self.assertEqual(self.parent.sub_items.count(), 2)
        self.assertFalse(LicenseItemPlan.objects.filter(import_item=self.item).exists())

    def test_standalone_does_not_create_a_child(self):
        self.child.delete()
        boe = self._boe("No group")
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        self.assertFalse(self.parent.sub_items.exists())
        self.assertEqual(self._resolve([row])["BOE", row.pk], Attribution())

    def test_edit_rechecks_attribution_after_product_or_source_changes(self):
        boe = self._boe(self.child.name)
        row = self.make_debit_row(boe, self.item, Decimal("1"))
        save_boe_with_rows(instance=boe, validated_data={})
        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item_id, self.child.pk)

        save_boe_with_rows(instance=boe, validated_data={"comments": "Unrelated edit"})
        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item_id, self.child.pk)

        save_boe_with_rows(instance=boe, validated_data={"product_name": "Corrected BOE product"})
        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item.name, "Corrected BOE product")

        other_source = self.make_item(self.licence, 2)
        other_source.items.add(ItemNameModel.objects.create(name="Standalone corrected source"))
        save_boe_with_rows(
            instance=boe, validated_data={},
            item_rows=[{"id": row.pk, "sr_number": other_source}],
        )
        row.refresh_from_db()
        self.assertEqual(row.sr_number_id, other_source.pk)
        self.assertIsNone(row.attributed_sub_item_id)

    def test_unverified_parent_and_shared_product_across_sources_are_exceptions(self):
        other_source = self.make_item(self.licence, 2)
        other_source.items.add(self.parent, ItemNameModel.objects.create(name="Other parent"))
        boe = self._boe("Unverified Product")
        row = self.make_debit_row(boe, self.item, Decimal("1"))
        other = self.make_debit_row(boe, other_source, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        self.assertEqual(self._resolve([row, other]), {
            ("BOE", row.pk): Attribution(exception="ambiguous_boe_product_source"),
            ("BOE", other.pk): Attribution(exception="unverified_parent"),
        })
        self.assertEqual(self.parent.sub_items.count(), 1)

    def test_boe_product_named_like_the_group_head_is_carried_by_the_parent_without_exception(self):
        """The head of a planning group is itself a member (owner 2026-12-23): not an exception, no child is created."""
        boe = self._boe(self.parent.name)
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        self.assertEqual(self._resolve([row]), {("BOE", row.pk): Attribution()})
        self.assertEqual(self.parent.sub_items.count(), 1)

    def test_boe_with_multiple_verified_sources_under_one_parent_creates_one_child(self):
        sibling = self.make_item(self.licence, 2)
        sibling.items.add(self.parent)
        boe = self._boe("Shared product")
        first = self.make_debit_row(boe, self.item, Decimal("1"))
        second = self.make_debit_row(boe, sibling, Decimal("2"))
        self.assertEqual(self._resolve([first])["BOE", first.pk].pending_product, "Shared product")

        save_boe_with_rows(instance=boe, validated_data={})

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.attributed_sub_item.name, "Shared product")
        self.assertEqual(first.attributed_sub_item_id, second.attributed_sub_item_id)
        self.assertEqual(self.parent.sub_items.count(), 2)

    def test_tombstoned_child_cannot_match_new_boe_but_historical_link_survives(self):
        ItemNameModel.objects.create(name="Active product", parent=self.parent)
        self.child.is_tombstone = True
        self.child.save(update_fields=["is_tombstone"])
        boe = self._boe(self.child.name)
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        self.assertIsNone(row.attributed_sub_item_id)
        self.assertEqual(self._resolve([row])["BOE", row.pk], Attribution(exception="inactive_child_mapping"))
        type(row).objects.filter(pk=row.pk).update(attributed_sub_item=self.child)
        self.assertEqual(self._resolve([row])["BOE", row.pk], Attribution(self.child.pk))

    def test_deactivated_child_establishes_group_for_a_new_verified_product(self):
        self.child.is_active = False
        self.child.save(update_fields=["is_active"])
        boe = self._boe("New product replacing an inactive one")
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item.parent_id, self.parent.pk)
        self.assertTrue(row.attributed_sub_item.is_active)

    def test_exact_approved_alias_uses_existing_child(self):
        name = "Approved product alias"
        ImportItemMappingApproval.objects.create(
            description_key=name, key_hash=exact_hash(name), description=name,
            item=self.child, status=ImportItemMappingApproval.USER_APPROVED,
        )
        boe = self._boe(name)
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item_id, self.child.pk)
        self.assertEqual(self.parent.sub_items.count(), 1)

    def test_allotment_uses_its_actual_source_and_persisted_child_without_product_matching(self):
        allotment = AllotmentModel.objects.create(company=self.company, item_name=self.child.name)
        row = AllotmentItems.objects.create(item=self.item, allotment=allotment)
        self.assertEqual(self._resolve(allotment_rows=[row])["ALLOTMENT", row.pk],
                         Attribution(exception="unattributed_allotment"))
        row.planning_target_item = self.child
        row.save(update_fields=["planning_target_item"])
        self.child.is_active = False
        self.child.save(update_fields=["is_active"])
        self.assertEqual(self._resolve(allotment_rows=[row])["ALLOTMENT", row.pk], Attribution(self.child.pk))

        other_parent = ItemNameModel.objects.create(name="Unrelated parent")
        other_source = self.make_item(self.licence, 2)
        other_source.items.add(other_parent)
        row.item = other_source
        row.save(update_fields=["item"])
        self.assertEqual(self._resolve(allotment_rows=[row])["ALLOTMENT", row.pk],
                         Attribution(exception="conflicting_child_relationship"))

    def test_linked_allotment_supplies_verified_child(self):
        boe = self._boe("Name not in master")
        row = self.make_debit_row(boe, self.item, Decimal("1"), Decimal("1"))
        allotment = AllotmentModel.objects.create(company=self.company, item_name="Allotment label")
        link = AllotmentItems.objects.create(item=self.item, allotment=allotment, planning_target_item=self.child)
        BOEAllotmentAllocation.objects.create(row_details=row, allotment_item=link)

        save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item_id, self.child.pk)
        self.assertEqual(self.parent.sub_items.count(), 1)

    def test_allotment_preserves_legacy_plan_link_for_a_recorded_source(self):
        sibling_source = self.make_item(self.licence, 2)
        plan = LicenseItemPlan.objects.create(
            import_item=sibling_source, item_name=self.child,
            allocation_provenance={"source_item_ids": [sibling_source.pk, str(self.item.pk)]},
        )
        allotment = AllotmentModel.objects.create(company=self.company, item_name="Allocation")
        row = AllotmentItems.objects.create(item=self.item, allotment=allotment, plan_line=plan)
        self.assertEqual(self._resolve(allotment_rows=[row])["ALLOTMENT", row.pk], Attribution(self.child.pk))

    def test_backfill_dry_run_leaves_selected_and_unselected_records_unchanged(self):
        boe = self._boe("Historical product")
        row = self.make_debit_row(boe, self.item, Decimal("1"))
        other = self._boe("Other historical product")
        other_row = self.make_debit_row(other, self.item, Decimal("1"))
        output = StringIO()
        call_command("backfill_boe_sub_items", "--boe-id", str(boe.pk), stdout=output)
        self.assertIn("would create child 'Historical product'", output.getvalue())
        self.assertEqual(self.parent.sub_items.count(), 1)

        call_command("backfill_boe_sub_items", "--boe-id", str(boe.pk), "--apply", stdout=output)
        row.refresh_from_db()
        other_row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item.name, "Historical product")
        self.assertIsNone(other_row.attributed_sub_item_id)

    def test_mds_child_conflict_preserves_boe_and_rolls_back_local_child(self):
        self._check_mds_failure(MDSRejection(), "mds_child_rejected", mirror_existing=True)

    def test_mds_outage_preserves_boe_and_retry_creates_child(self):
        self._check_mds_failure(MDSFailure("unreachable"), "mds_child_unavailable")

    def test_boe_creates_membership_in_its_confirmed_norm_and_reuses_global_product(self):
        first, second = self._norm_scopes()
        existing = ItemNameModel.objects.create(name="A global product")
        ItemNameChildMembership.objects.create(norm_parent=second, product=existing)
        boe = self._boe(existing.name)
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        self.assertEqual(row.attributed_sub_item_id, existing.pk)
        self.assertEqual(row.child_membership.norm_parent_id, first.pk)
        self.assertEqual(ItemNameModel.objects.filter(name=existing.name).count(), 1)
        self.assertFalse(LicenseItemPlan.objects.filter(import_item=self.item).exists())

    def test_same_global_product_allotments_resolve_only_their_confirmed_memberships(self):
        first, second = self._norm_scopes()
        second_source = self.make_item(self.licence, 2)
        second_source.items.add(self.parent)
        type(second_source).objects.filter(pk=second_source.pk).update(confirmed_norm_parent=second)
        member_a = ItemNameChildMembership.objects.get(norm_parent=first, product=self.child)
        member_b = ItemNameChildMembership.objects.get(norm_parent=second, product=self.child)
        allotment = AllotmentModel.objects.create(company=self.company, item_name=self.child.name)
        allot_a = AllotmentItems.objects.create(item=self.item, allotment=allotment, child_membership=member_a)
        allot_b = AllotmentItems.objects.create(item=second_source, allotment=allotment, planning_target_item=self.child)
        resolved = load_attributions([], [allot_a, allot_b], {})
        self.assertEqual(resolved["ALLOTMENT", allot_a.pk].child_membership_id, member_a.pk)
        self.assertEqual(resolved["ALLOTMENT", allot_b.pk].child_membership_id, member_b.pk)

        AllotmentItems.objects.filter(pk=allot_b.pk).update(planning_sion_key=first.norm.norm_class)
        resolved = load_attributions([], [allot_b], {})
        self.assertEqual(resolved["ALLOTMENT", allot_b.pk].exception, "conflicting_child_relationship")

        AllotmentItems.objects.filter(pk=allot_b.pk).update(planning_sion_key="", child_membership=member_a)
        resolved = load_attributions([], [allot_b], {})
        self.assertEqual(resolved["ALLOTMENT", allot_b.pk].exception, "conflicting_child_relationship")

    def test_boe_with_multiple_norm_scopes_does_not_create_from_shared_product_text(self):
        _, second = self._norm_scopes()
        second_source = self.make_item(self.licence, 2)
        second_source.items.add(self.parent)
        type(second_source).objects.filter(pk=second_source.pk).update(confirmed_norm_parent=second)
        boe = self._boe("BOE product across scopes")
        first = self.make_debit_row(boe, self.item, Decimal("1"))
        other = self.make_debit_row(boe, second_source, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        resolved = load_attributions([first, other], [], {})
        self.assertEqual({decision.exception for decision in resolved.values()}, {"ambiguous_boe_product_source"})
        self.assertFalse(ItemNameModel.objects.filter(name=boe.product_name).exists())

    def test_mixed_legacy_and_scoped_sources_cannot_create_from_shared_product_text(self):
        self._norm_scopes()
        legacy_source = self.make_item(self.licence, 2)
        legacy_source.items.add(self.parent)
        boe = self._boe("Mixed legacy product")
        first = self.make_debit_row(boe, self.item, Decimal("1"))
        other = self.make_debit_row(boe, legacy_source, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        resolved = self._resolve([first, other])
        self.assertEqual({decision.exception for decision in resolved.values()}, {"ambiguous_boe_product_source"})
        self.assertFalse(ItemNameModel.objects.filter(name=boe.product_name).exists())

    def test_exact_approved_alias_registers_the_existing_product_in_the_confirmed_scope(self):
        first, _ = self._norm_scopes()
        product = ItemNameModel.objects.create(name="Approved global product")
        alias = "Approved scoped description"
        ImportItemMappingApproval.objects.create(
            description_key=alias, key_hash=exact_hash(alias), description=alias,
            item=product, status=ImportItemMappingApproval.USER_APPROVED,
        )
        boe = self._boe(alias)
        row = self.make_debit_row(boe, self.item, Decimal("1"))

        save_boe_with_rows(instance=boe, validated_data={})

        row.refresh_from_db()
        self.assertEqual(row.child_membership.norm_parent_id, first.pk)
        self.assertEqual(row.attributed_sub_item_id, product.pk)
        self.assertFalse(ItemNameModel.objects.filter(name=alias).exists())

    def test_scoped_attribution_rejects_changed_export_norm_or_full_link_set(self):
        first, second = self._norm_scopes()
        boe = self._boe(self.child.name)
        row = self.make_debit_row(boe, self.item, Decimal("1"))
        self.assertEqual(load_attributions([row], [], {})["BOE", row.pk].child_id, self.child.pk)

        export = LicenseExportItemModel.objects.create(license=self.licence, norm_class=second.norm)
        self.assertEqual(load_attributions([row], [], {})["BOE", row.pk].exception, "unverified_parent")
        LicenseExportItemModel.objects.filter(pk=export.pk).update(norm_class=first.norm)
        self.item.items.add(ItemNameModel.objects.create(name="Conflicting current parent"))
        self.assertEqual(load_attributions([row], [], {})["BOE", row.pk].exception, "unverified_parent")

    def _norm_scopes(self):
        head = HeadSIONNormsModel.objects.create(name="Attribution scope test")
        first, second = [
            ItemNameNormMembership.objects.create(
                norm=SionNormClassModel.objects.create(head_norm=head, norm_class=code, is_active=True),
                parent=self.parent,
            ) for code in ("E1", "E2")
        ]
        for scope in (first, second):
            ItemNameChildMembership.objects.create(norm_parent=scope, product=self.child)
        type(self.item).objects.filter(pk=self.item.pk).update(confirmed_norm_parent=first)
        return first, second

    def _check_mds_failure(self, failure, expected, *, mirror_existing=False):
        boe = self._boe("Prior product")
        row = self.make_debit_row(boe, self.item, Decimal("1"))
        client = Mock()
        client.create_master.side_effect = [failure, {}]
        open_client = partial(nullcontext, client)
        with (
            self.settings(MDS_ENABLED=True, MDS_MODELS={"core.ItemNameModel": {}}),
            patch("apps.core.mds_write._create_client_mods", return_value=(open_client, MDSFailure, MDSRejection)),
        ):
            save_boe_with_rows(instance=boe, validated_data={"product_name": "Centrally Managed Product"})
            row.refresh_from_db()
            boe.refresh_from_db()
            self.assertTrue(type(boe).objects.filter(pk=boe.pk, product_name="Centrally Managed Product").exists())
            self.assertIsNone(row.attributed_sub_item_id)
            self.assertEqual(row.sub_item_attribution_exception, expected)
            self.assertEqual(self._resolve([row])["BOE", row.pk].exception, expected)
            self.assertFalse(self.parent.sub_items.filter(name="Centrally Managed Product").exists())

            if mirror_existing:
                ItemNameModel.objects.create(parent=self.parent, name="Centrally Managed Product")
            save_boe_with_rows(instance=boe, validated_data={})
            row.refresh_from_db()
            self.assertEqual(row.attributed_sub_item.name, "Centrally Managed Product")
            self.assertEqual(row.sub_item_attribution_exception, "")
        client.create_master.assert_called_with(
            "core.ItemNameModel", {"name": "Centrally Managed Product", "parent": self.parent.name},
        )
        self.assertEqual(client.create_master.call_count, 1 if mirror_existing else 2)
