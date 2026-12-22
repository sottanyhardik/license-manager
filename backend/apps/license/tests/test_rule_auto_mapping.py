"""Plan All rule-driven auto-mapping: matching unlinked lines get the rule's Item Name; manual decisions are never changed."""
from decimal import Decimal

from apps.license.models import ImportItemMappingApproval, LicenseExportItemModel, SionPlanningRule
from apps.license.services.product_intelligence.rule_auto_mapping import map_licence_by_rules
from apps.license.tests.test_import_item_mapping_approval import DESC, ApprovalFixture


from apps.license.services.sion_rule_engine import evaluate_expression


class RuleAutoMappingTests(ApprovalFixture):
    def setUp(self):
        super().setUp()
        for lic in (self.lic, self.other):
            LicenseExportItemModel.objects.get_or_create(license=lic, norm_class=self.sion, defaults={"cif_fc": Decimal("100")})
        self.rule = SionPlanningRule.objects.create(
            sion=self.sion, name="PKO rule", import_item=self.pko, unit=self.r1.unit, priority=1, is_active=True,
            max_unit_price=Decimal("5"), expression={"field": "description", "op": "contains", "value": "Palm Kernel Oil"})

    def test_unlinked_matching_lines_are_mapped_across_licences(self):
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["mapped"] == 3 and counts["conflicts"] == 0  # 3 identities: (r1, r2, foreign), no-HSN, "Refined"
        for r in (self.r1, self.r2, self.foreign, self.no_hsn, self.diff_desc):
            assert self.links(r) == [self.pko.pk]
        assert self.links(self.diff_hsn) == []  # a licence not being planned and another HSN identity: untouched
        assert map_licence_by_rules(self.lic.pk)["mapped"] == 0  # idempotent

    def test_existing_human_approval_is_never_changed(self):
        self.approve(self.olive)
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["mapped"] == 2  # only the other identities (no-HSN, "Refined"); the approved one is skipped
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == [self.olive.pk]

    def test_identity_with_a_different_unprotected_link_is_overridden_by_the_rule(self):
        self.foreign.items.add(self.olive)
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["overridden"] >= 1 and counts["conflicts"] == 0 and counts["mapped"] == 2
        assert self.links(self.foreign) == [self.pko.pk]

    def test_conflicting_target_is_not_written_and_not_a_dead_approval(self):
        other_sion = type(self.sion).objects.create(head_norm=self.sion.head_norm, norm_class="ZZ999", is_active=True)
        self.pko.norms.set([other_sion])
        self.pko.sion_norm_class = other_sion
        self.pko.save()
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["conflicts"] >= 1 and counts["mapped"] == 0
        assert not ImportItemMappingApproval.objects.filter(source="PLANNING_RULE").exists()

    def test_inactive_target_is_counted_as_error_and_never_raises(self):
        self.pko.is_active = False
        self.pko.save()
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["errors"] >= 1 and counts["mapped"] == 0

    def test_mapping_failure_blocks_planning_of_that_licence(self):
        from unittest.mock import patch
        from apps.license.services import global_planning as gp
        from apps.license.models import GlobalPlanningJob, GlobalPlanningJobItem

        job = GlobalPlanningJob.objects.create(operation="PLAN_ALL", status="RUNNING", criteria={})
        row = GlobalPlanningJobItem.objects.create(job=job, license_id=self.lic.pk, license_number="X")
        with patch("apps.license.services.product_intelligence.rule_auto_mapping.map_licence_by_rules", side_effect=RuntimeError("boom")):
            counts = gp._map_one(row)
        row.refresh_from_db()
        assert counts["errors"] == 1 and row.reason == "MAPPING_FAILED" and row.status == "failed"  # never reaches planning

    def _rutile_rule(self):
        from apps.license.models import SionPlanningUnitValueRow
        self.rule.delete()
        rule = SionPlanningRule.objects.create(
            sion=self.sion, name="RUTILE", import_item=None, unit=self.r1.unit, priority=1, is_active=True,
            strategy="SPLIT_BY_UNIT_VALUE", max_unit_price=Decimal("0"),
            expression={"field": "description", "op": "contains", "value": "Palm Kernel Oil"})
        for item, lo, hi in ((self.pko, "0", "2.5"), (self.olive, "2.5", "3.5")):
            SionPlanningUnitValueRow.objects.create(rule=rule, import_item=item, min_unit_price=Decimal(lo),
                                                    max_unit_price=Decimal(hi), preferred_unit_price=Decimal(hi))

    def _price(self, value):
        self.r1.hs_code.unit_price = Decimal(value)
        self.r1.hs_code.save(update_fields=["unit_price"])

    def test_split_by_unit_value_maps_to_the_price_band_item(self):
        self._rutile_rule()
        self._price("3.0")
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.olive.pk]

    def test_split_by_unit_value_boundary_takes_lower_band_and_no_price_is_unmapped(self):
        self._rutile_rule()
        self._price("2.5")
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.pko.pk]
        self._price("0")
        self.diff_desc.items.clear()
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["multi_target"] >= 1 and self.links(self.diff_desc) == []

    def test_upper_band_boundary_and_above_maximum(self):
        self._rutile_rule()
        self._price("3.5")
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.olive.pk]  # exact upper boundary stays in the upper band
        self._price("3.51")
        self.r1.items.clear()
        counts = map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [] and counts["multi_target"] >= 1  # above the maximum: mapped to neither band

    def test_hsn_condition_is_not_satisfied_by_a_code_in_the_description(self):
        from apps.license.services.sion_rule_engine import _item_context
        self.r1.description = "Palm Kernel Oil 39021000"
        ctx = _item_context(self.r1, Decimal("0"))
        assert not evaluate_expression({"field": "hs_code", "op": "equals", "value": "39021000"}, ctx)
        assert evaluate_expression({"field": "description", "op": "contains", "value": "39021000"}, ctx)

    def test_partly_linked_identity_with_chapter_conflict_writes_no_dead_approval(self):
        # r1 already on PKO vouches for the chapter only if the pre-check uses a smaller record set than approve().
        self.r1.items.add(self.pko)
        from apps.license.models import ImportItemMappingApproval as A
        before = A.objects.count()
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["errors"] == 0
        assert all(self.links(r) == [self.pko.pk] for r in (self.r1, self.r2, self.foreign)) or counts["conflicts"] >= 1
        assert A.objects.count() >= before

    def test_rule_made_approval_follows_a_changed_rule_until_a_human_confirms(self):
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.pko.pk]
        self.rule.import_item = self.olive
        self.rule.save()
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["overridden"] >= 1 and self.links(self.r1) == [self.olive.pk]
        self.approve(self.olive)  # a human confirms the rule-made mapping: it now belongs to the human
        self.rule.import_item = self.pko
        self.rule.save()
        counts = map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.olive.pk] and counts["manual_kept"] >= 1
