"""The group parent's own Link rule: the rule item is linked to a line only when its condition matches (no rule = always)."""
from decimal import Decimal

from apps.core.models import ItemNameNormMembership
from apps.license.models import LicenseExportItemModel, SionPlanningRule
from apps.license.services.group_membership_sync import sync_group_members, sync_parent_condition
from apps.license.services.product_intelligence.rule_auto_mapping import map_licence_by_rules
from apps.license.tests.test_import_item_mapping_approval import ApprovalFixture

REFINED = {"field": "description", "op": "contains", "value": "Refined"}  # only diff_desc ("Refined ...") matches


class ParentLinkRuleTests(ApprovalFixture):
    def setUp(self):
        super().setUp()
        for lic in (self.lic, self.other):
            LicenseExportItemModel.objects.get_or_create(license=lic, norm_class=self.sion, defaults={"cif_fc": Decimal("100")})
        self.rule = SionPlanningRule.objects.create(
            sion=self.sion, name="PKO rule", import_item=self.pko, unit=self.r1.unit, priority=1, is_active=True,
            max_unit_price=Decimal("5"), expression={"field": "description", "op": "contains", "value": "Palm Kernel Oil"})
        sync_group_members(self.sion, self.pko, [self.olive])

    def test_without_a_parent_rule_the_parent_always_links(self):
        map_licence_by_rules(self.lic.pk)
        assert sorted(self.links(self.r1)) == sorted([self.pko.pk, self.olive.pk])

    def test_parent_with_a_rule_links_only_matching_lines_and_members_still_follow(self):
        sync_parent_condition(self.sion, self.pko, {"group_parent_condition": REFINED})
        map_licence_by_rules(self.lic.pk)
        assert self.links(self.r1) == [self.olive.pk]  # no match: the parent is not linked, its member is
        assert sorted(self.links(self.diff_desc)) == sorted([self.pko.pk, self.olive.pk])

    def test_parent_rule_is_saved_cleared_and_never_overwritten_by_a_payload_without_it(self):
        sync_parent_condition(self.sion, self.pko, {"group_parent_condition": REFINED})
        membership = ItemNameNormMembership.objects.get(norm=self.sion, parent=self.pko)
        assert membership.match_expression == REFINED
        sync_parent_condition(self.sion, self.pko, {})  # key absent: untouched
        membership.refresh_from_db()
        assert membership.match_expression == REFINED
        sync_parent_condition(self.sion, self.pko, {"group_parent_condition": None})
        membership.refresh_from_db()
        assert membership.match_expression is None

    def test_member_link_rule_endpoint_saves_the_parent_rule(self):
        from rest_framework.test import APIClient

        from apps.accounts.models import User
        client = APIClient()
        client.force_authenticate(User.objects.create_superuser(username="plr", email="plr@example.com", password="x" * 12))
        url = "/api/sion-planning-rules/member-link-rule/"
        body = {"sion": self.sion.pk, "parent": self.pko.pk, "product": self.pko.pk, "expression": REFINED}
        assert client.post(url, body, format="json").status_code == 200
        assert ItemNameNormMembership.objects.get(norm=self.sion, parent=self.pko).match_expression == REFINED
        assert client.post(url, {**body, "expression": None}, format="json").status_code == 200
        assert ItemNameNormMembership.objects.get(norm=self.sion, parent=self.pko).match_expression is None


class SkippedSourceReasonTests(ApprovalFixture):
    """The save message for a source line a description approval skipped names the real reason."""

    def test_reasons(self):
        from unittest import mock

        from apps.license.models.description_mapping import ImportItemNameOverride
        from apps.license.services.product_intelligence import import_item_approval as ia
        assert "Nothing was changed" in ia._skipped_source_reason(self.r1.pk)
        with mock.patch("apps.license.services.norm_import_mapping.configured_source_ids", return_value={self.r1.pk}):
            assert "norm workflow" in ia._skipped_source_reason(self.r1.pk)
        ImportItemNameOverride.objects.create(import_item=self.r1, item_ids=[])
        assert "row override" in ia._skipped_source_reason(self.r1.pk)


class ConfirmSelectedParentTests(ApprovalFixture):
    """Workspace Confirm on a norm-governed line confirms the chosen Item Name as its norm parent."""

    def test_confirm_sets_norm_parent(self):
        from apps.license.services import norm_import_mapping as nim
        LicenseExportItemModel.objects.get_or_create(license=self.lic, norm_class=self.sion, defaults={"cif_fc": Decimal("100")})
        sync_group_members(self.sion, self.pko, [self.olive])
        out = nim.confirm_selected_parent(self.r1.pk, self.r1.mapping_source_revision, [self.pko.pk], None)
        assert out["action"] == "NORM_PARENT_CONFIRMED"
        self.r1.refresh_from_db()
        assert self.r1.confirmed_norm_parent.parent_id == self.pko.pk
        assert nim.confirm_selected_parent(self.r1.pk, self.r1.mapping_source_revision, [self.pko.pk], None) is None  # already confirmed

    def test_confirm_adds_a_new_parent_to_the_licence_sion(self):
        from apps.license.services import norm_import_mapping as nim
        LicenseExportItemModel.objects.get_or_create(license=self.lic, norm_class=self.sion, defaults={"cif_fc": Decimal("100")})
        sync_group_members(self.sion, self.pko, [self.olive])  # makes the SION norm-governed; olive is not a parent
        assert not ItemNameNormMembership.objects.filter(norm=self.sion, parent=self.olive).exists()
        assert nim.confirm_selected_parent(self.r1.pk, self.r1.mapping_source_revision, [self.olive.pk], None)
        self.r1.refresh_from_db()
        assert self.r1.confirmed_norm_parent.parent_id == self.olive.pk
        assert ItemNameNormMembership.objects.filter(norm=self.sion, parent=self.olive, is_active=True).exists()


class HsnChapterExceptionTests(ApprovalFixture):
    """An HSN outside the chapters an item is used for is refused, unless the caller adds the exception."""

    def test_chapter_mismatch_needs_the_exception_flag(self):
        from apps.license.services.product_intelligence import import_item_override as ov
        # PKO is used for the fixture's HSN chapter (15); this line is a dairy HSN (04).
        self.approve(self.pko)
        dairy = self.item(self.lic, 9, "04041020", "Whey for chapter test", "10")
        change = [{"import_item_id": dairy.pk, "item_ids": [self.pko.pk], "expected_item_ids": self.links(dairy), "scope": "global"}]
        refused = ov.save_changes(license_id=self.lic.pk, changes=change, user=self.user, extend_sion=True, allow_multiple=True)
        reasons = [c["reason"] for p in refused["propagation"] for c in p["conflict_details"]]
        assert any("outside the chapters" in reason for reason in reasons), reasons
        assert self.links(dairy) == []
        ov.save_changes(license_id=self.lic.pk, changes=change, user=self.user, extend_sion=True, allow_multiple=True, allow_new_hsn_chapter=True)
        assert self.links(dairy) == [self.pko.pk]
