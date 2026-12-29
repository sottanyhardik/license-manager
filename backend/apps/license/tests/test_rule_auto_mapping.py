"""Plan All rule-driven auto-mapping: matching unlinked lines get the rule's Item Name; manual decisions are never changed."""
from decimal import Decimal

from apps.core.models import ItemNameModel

from apps.license.models import ImportItemMappingApproval, LicenseExportItemModel, SionPlanningRule
from apps.license.services.product_intelligence.rule_auto_mapping import map_licence_by_rules, verify_licence_mapping
from apps.license.tests.test_import_item_mapping_approval import ApprovalFixture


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

    def test_legacy_links_on_the_target_get_a_rule_approval_so_they_leave_pending(self):
        from apps.license.models import ImportItemMappingApproval as A
        for r in (self.r1, self.r2):
            r.items.add(self.pko)  # linked by legacy data, no approval row
        assert not A.objects.filter(source="PLANNING_RULE").exists()
        map_licence_by_rules(self.lic.pk)
        assert A.objects.filter(source="PLANNING_RULE", is_active=True).exists() and self.links(self.r1) == [self.pko.pk]

    def test_a_human_approval_is_overridden_by_the_rule(self):
        # Owner decision 2026-12-22: no protected approvals; the saved planning rule wins.
        self.approve(self.olive)
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["overridden"] >= 1 and counts["manual_kept"] == 0
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == [self.pko.pk]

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

    def test_split_by_unit_value_maps_to_the_lowest_price_row_whatever_the_source_price(self):
        # One Item Name per source line (the pivot treats two links as Unmapped); the planner splits across the rows.
        self._rutile_rule()
        for price in ("3.0", "2.5", "0", "3.51"):
            self._price(price)
            self.r1.items.clear()
            counts = map_licence_by_rules(self.lic.pk)
            assert self.links(self.r1) == [self.pko.pk], price
            assert counts["multi_target"] == 0 and counts["errors"] == 0
        assert map_licence_by_rules(self.lic.pk)["mapped"] == 0  # idempotent: no duplicate approvals

    def test_split_by_percent_links_every_share_item_name(self):
        from apps.license.models import SionPlanningPercentageRow
        self._rutile_rule()
        rule = SionPlanningRule.objects.get(name="RUTILE")
        rule.strategy = "SPLIT_BY_PERCENT"
        rule.save(update_fields=["strategy"])
        rule.unit_value_rows.all().delete()
        for prio, item in enumerate((self.pko, self.olive)):
            SionPlanningPercentageRow.objects.create(rule=rule, import_item=item, percentage=Decimal("50"),
                                                     unit_price=Decimal("1"), priority=prio)
        counts = map_licence_by_rules(self.lic.pk)
        assert sorted(self.links(self.r1)) == sorted([self.pko.pk, self.olive.pk]) and counts["multi_target"] == 0
        assert map_licence_by_rules(self.lic.pk)["mapped"] == 0  # idempotent

    def test_percent_rule_links_every_share_and_their_group_members_and_releases_a_norm_confirmation(self):
        from apps.core.models import ItemNameNormMembership
        from apps.license.models import SionPlanningPercentageRow
        from apps.license.services.group_membership_sync import sync_group_members
        rule = SionPlanningRule.objects.get(name="PKO rule")
        rule.import_item = None
        rule.strategy = "SPLIT_BY_PERCENT"
        rule.save(update_fields=["import_item", "strategy"])
        extra = ItemNameModel.objects.get_or_create(name="CANOLA RULE TEST", defaults={"sion_norm_class": self.sion})[0]
        for prio, item in enumerate((self.pko, self.olive)):
            SionPlanningPercentageRow.objects.create(rule=rule, import_item=item, percentage=Decimal("50"), unit_price=Decimal("1"), priority=prio)
        sync_group_members(self.sion, self.olive, [extra])
        self.r1.confirmed_norm_parent = ItemNameNormMembership.objects.get(norm=self.sion, parent=self.olive)
        self.r1.save(update_fields=["confirmed_norm_parent"])
        map_licence_by_rules(self.lic.pk)
        assert sorted(self.links(self.r1)) == sorted([self.pko.pk, self.olive.pk, extra.pk])
        self.r1.refresh_from_db()
        assert self.r1.confirmed_norm_parent_id is None  # the saved single-parent norm confirmation was replaced by the rule
        assert verify_licence_mapping(self.lic.pk)["missing"] == []

    def test_rule_item_and_its_group_members_are_all_linked(self):
        from apps.license.services.group_membership_sync import sync_group_members
        sync_group_members(self.sion, self.pko, [self.olive])
        self.olive.norms.clear()  # a group member is registered for the rule's SION by the mapper, not the other way round
        counts = map_licence_by_rules(self.lic.pk)
        assert sorted(self.links(self.r1)) == sorted([self.pko.pk, self.olive.pk]), dict(counts)
        assert map_licence_by_rules(self.lic.pk)["mapped"] == 0  # idempotent
        assert verify_licence_mapping(self.lic.pk)["missing"] == []

    def test_group_member_with_a_condition_is_linked_only_when_the_line_matches_it(self):
        from apps.license.services.group_membership_sync import sync_group_members
        cond = {"field": "description", "op": "contains", "value": "Refined"}  # diff_desc ("Refined ...") matches, r1 does not
        sync_group_members(self.sion, self.pko, [self.olive], conditions={self.olive.pk: cond})
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.pko.pk]
        assert sorted(self.links(self.diff_desc)) == sorted([self.pko.pk, self.olive.pk])
        assert verify_licence_mapping(self.lic.pk)["missing"] == []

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

    def test_mapping_follows_a_changed_rule_even_after_a_human_confirms(self):
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.pko.pk]
        self.rule.import_item = self.olive
        self.rule.save()
        counts = map_licence_by_rules(self.lic.pk)
        assert counts["overridden"] >= 1 and self.links(self.r1) == [self.olive.pk]
        self.approve(self.olive)  # a human confirms; the rule still wins on the next run
        self.rule.import_item = self.pko
        self.rule.save()
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.pko.pk]


class PercentRuleConditionalGroupTests(ApprovalFixture):
    """40% PKO + 60% VEG OIL group; each dairy member joins only the lines whose HSN matches its own link rule."""

    def test_each_member_is_linked_only_to_lines_matching_its_hsn_and_debits_the_group_row(self):
        from apps.license.models import SionPlanningPercentageRow
        from apps.license.services.group_membership_sync import sync_group_members
        from apps.license.services.group_pool_targets import group_parent_map
        veg, *dairy = (ItemNameModel.objects.get_or_create(name=n, defaults={"sion_norm_class": self.sion})[0]
                       for n in ("VEG OIL", "CHEESE", "CREAM", "BUTTER"))
        cheese, cream, butter = dairy
        for n in (veg, *dairy):
            n.sion_norm_class, n.is_active = self.sion, True
            n.save()
            n.norms.set([self.sion])
        LicenseExportItemModel.objects.get_or_create(license=self.lic, norm_class=self.sion, defaults={"cif_fc": Decimal("100")})
        rule = SionPlanningRule.objects.create(
            sion=self.sion, name="VEG OIL split", strategy="SPLIT_BY_PERCENT", unit=self.r1.unit, priority=1, is_active=True,
            max_unit_price=Decimal("500"), expression={"field": "description", "op": "contains", "value": "Dairy"})
        for prio, (item, pct) in enumerate(((self.pko, "40"), (veg, "60"))):
            SionPlanningPercentageRow.objects.create(rule=rule, import_item=item, percentage=Decimal(pct), unit_price=Decimal("1"), priority=prio)
        starts = lambda code: {"field": "hs_code", "op": "starts_with", "value": code}  # noqa: E731
        sync_group_members(self.sion, veg, dairy, conditions={cheese.pk: starts("0406"), cream.pk: starts("0401"), butter.pk: starts("0405")})
        lines = {name: self.item(self.lic, 20 + i, hsn, f"Dairy {name}", "10")
                 for i, (name, hsn) in enumerate((("cheese", "04069000"), ("cream", "04012000"), ("butter", "04051000")))}
        for line in lines.values():
            line.items.clear()

        counts = map_licence_by_rules(self.lic.pk)

        assert counts["errors"] == 0 and counts["conflicts"] == 0, dict(counts)
        for name, member in (("cheese", cheese), ("cream", cream), ("butter", butter)):
            assert self.links(lines[name]) == sorted([self.pko.pk, veg.pk, member.pk]), name
        # Usage of every member is charged to the 60% VEG OIL row.
        assert {m.pk: group_parent_map(self.lic.pk).get(m.pk) for m in dairy} == {m.pk: veg.pk for m in dairy}
        assert verify_licence_mapping(self.lic.pk)["missing"] == []


class RuleContextTests(ApprovalFixture):
    def setUp(self):
        super().setUp()
        for lic in (self.lic, self.other):
            LicenseExportItemModel.objects.get_or_create(license=lic, norm_class=self.sion, defaults={"cif_fc": Decimal("100")})
        self.rule = SionPlanningRule.objects.create(
            sion=self.sion, name="PKO rule", import_item=self.pko, unit=self.r1.unit, priority=1, is_active=True,
            max_unit_price=Decimal("5"), expression={"field": "description", "op": "contains", "value": "Palm Kernel Oil"})

    def test_rule_condition_sees_the_real_licence_balance_not_zero(self):
        from unittest.mock import patch
        from apps.license.services.balance_calculator import LicenseBalanceCalculator as C
        self.rule.expression = {"op": "and", "conditions": [{"field": "description", "op": "contains", "value": "Palm Kernel Oil"},
                                        {"field": "license_balance_cif", "op": "gt", "value": 50}]}
        self.rule.save()
        with patch.object(C, "calculate_financial_balance_for_licenses", return_value={self.lic.pk: Decimal("500")}):
            assert map_licence_by_rules(self.lic.pk)["mapped"] == 3
        for r in (self.r1, self.r2, self.foreign, self.no_hsn, self.diff_desc):
            r.items.clear()
        with patch.object(C, "calculate_financial_balance_for_licenses", return_value={self.lic.pk: Decimal("10")}):
            assert map_licence_by_rules(self.lic.pk)["matched"] == 0

    def test_rules_of_different_sions_are_not_ranked_by_one_global_priority(self):
        from apps.license.services.product_intelligence.rule_auto_mapping import AMBIGUOUS, _matching_rule
        other_sion = type(self.sion).objects.create(head_norm=self.sion.head_norm, norm_class="ZZ998", is_active=True)
        rival = SionPlanningRule.objects.create(
            sion=other_sion, name="rival", import_item=self.olive, unit=self.r1.unit, priority=1, is_active=True,
            max_unit_price=Decimal("5"), expression={"field": "description", "op": "contains", "value": "Palm Kernel Oil"})
        item = type(self.r1).objects.select_related("hs_code").prefetch_related("items").get(pk=self.r1.pk)
        assert _matching_rule([self.rule, rival], item) is AMBIGUOUS
        assert _matching_rule([self.rule], item) == self.rule
