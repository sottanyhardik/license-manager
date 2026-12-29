from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from apps.license.services.product_intelligence import description_mapping as dm

from apps.core.models import SionNormClassModel
from apps.license.models import (
    ImportItemMappingApproval, ImportItemMappingApprovalVersion, ImportItemNameOverride, LicenseImportItemsModel,
    ProductIntelAuditEvent,
)
from apps.license.services.product_intelligence import import_item_approval as approval
from apps.license.tests.test_import_item_mapping_approval import DESC, HSN, ApprovalFixture
from apps.license.tests.test_item_pivot_intelligence import IntelligenceFixture

QUEUE = "/api/item-pivot/matching/item-name-mapping/import/approvals/"


def payload(row, item_ids):
    return {
        "workspace": True, "description": row["description"], "hsn_code": row["hsn"],
        "source_id": row["source_id"], "source_revision": row["source_revision"],
        "expected_version": row["version"], "item_ids": item_ids,
        "reapproval_sources": row["reapproval_sources"],
    }


class MappingWorkspaceTests(ApprovalFixture):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def read(self, q="Palm Kernel Oil", **filters):
        response = self.client.get(QUEUE, {"view": "workspace", "tab": "import", "q": q, **filters})
        assert response.status_code == 200, response.content
        return response.json()

    def row_for(self, description=DESC, hsn=HSN):
        return next(row for row in self.read()["rows"] if (row["description"], row["hsn"]) == (description, hsn))

    def confirm(self, body, status):
        response = self.client.post(QUEUE + "save/", body, format="json")
        assert response.status_code == status, response.content
        return response.json()

    def test_pending_count_is_served_from_cache_until_a_mapping_commit_drops_it(self):
        from django.core.cache import cache
        from django.test.utils import CaptureQueriesContext
        from apps.license.services.product_intelligence.item_name_mapping import drop_counts_cache
        from apps.license.services.product_intelligence.mapping_workspace import PENDING_COUNT_KEY, workspace_rows
        cache.delete(PENDING_COUNT_KEY)
        first = workspace_rows(count_only=True)
        with CaptureQueriesContext(connection) as queries:
            assert workspace_rows(count_only=True) == first
        assert len(queries) == 0
        drop_counts_cache()
        assert cache.get(PENDING_COUNT_KEY) is None
        assert workspace_rows(count_only=True) == first

    def test_exact_hsn_filter_does_not_change_tab_counts(self):
        unfiltered = self.read()
        filtered = self.read(hsn=HSN)
        assert filtered["total"] < unfiltered["total"]
        assert filtered["counts"] == unfiltered["counts"]
        assert {row["hsn"] for row in filtered["rows"]} == {HSN}

    def test_sion_filter_keeps_only_pending_rows_of_licences_with_that_norm(self):
        unfiltered = self.read()
        assert self.read(sion="NO-SUCH-NORM")["rows"] == []
        sions = sorted({code for row in unfiltered["rows"] for code in row["sions"]})
        assert sions, "fixture rows must carry a SION"
        filtered = self.read(sion=sions[0])
        assert filtered["rows"] and all(sions[0] in row["sions"] for row in filtered["rows"])
        assert filtered["counts"] == unfiltered["counts"]

    def test_active_only_hides_pending_rows_of_expired_licences(self):
        from datetime import date, timedelta
        from apps.license.models import LicenseDetailsModel
        everything = self.read()
        assert everything["rows"]
        LicenseDetailsModel.objects.update(license_expiry_date=date.today() - timedelta(days=1))
        assert self.read()["rows"], "the default (switch off) still lists expired licences"
        assert self.read(active_only="true")["rows"] == []
        LicenseDetailsModel.objects.update(license_expiry_date=date.today() + timedelta(days=30))
        assert len(self.read(active_only="true")["rows"]) == len(everything["rows"])

    def test_pending_exact_propagation_future_matching_and_unchanged_retry(self):
        similar = self.item(self.lic, 23, HSN, "PALM KERNEL OIL ", "1")
        page = self.read()
        row = self.row_for()
        assert row["occurrences"] == 3 and row["licences"] == ["PIVOT-INT-000", "PIVOT-INT-001"]
        assert any(candidate["description"] == similar.description and candidate["similarity"] == 100 for candidate in row["related"])
        assert any(candidate["hsn"] != HSN for candidate in row["related"])
        request = payload(row, [self.pko.pk, self.olive.pk])
        result = self.confirm(request, 201)
        assert set(result["affected_record_ids"]) == {self.r1.pk, self.r2.pk, self.foreign.pk}
        assert result["counts"]["import"] == page["counts"]["import"] - 1
        assert row["key"] not in {pending["key"] for pending in self.read()["rows"]}
        assert self.links(similar) == self.links(self.diff_hsn) == []
        assert self.confirm(request, 200)["approval"]["version"] == 1
        self.confirm({**request, "item_ids": [self.pko.pk]}, 409)
        assert ImportItemMappingApprovalVersion.objects.count() == 1
        with self.captureOnCommitCallbacks(execute=True):
            exact, variant = LicenseImportItemsModel.objects.bulk_create([
                LicenseImportItemsModel(license=self.other, serial_number=25 + i, description=text, hs_code=self.r1.hs_code)
                for i, text in enumerate((DESC, similar.description))
            ])
        assert set(self.links(exact)) == {self.pko.pk, self.olive.pk}
        assert self.links(variant) == []

    def test_existing_links_can_be_approved_without_rewriting_and_leave_no_actionable_child(self):
        nearby = self.item(self.lic, 23, HSN, DESC + " ", "1")
        records = [self.r1, self.r2, self.foreign, *[
            self.item(self.lic, serial, HSN, DESC, "1") for serial in range(24, 27)
        ]]
        for record in records:
            record.items.add(self.pko)
        row = self.row_for()
        request = payload(row, [self.pko.pk])
        result = self.confirm(request, 201)
        assert result["applied"] == 0
        assert result["unchanged"] == 6
        assert result["confirmed_keys"] == [row["key"]]
        assert self.confirm(request, 200)["unchanged"] == 6
        assert row["key"] not in {child["key"] for child in self.row_for(nearby.description)["related"]}
        assert ImportItemMappingApprovalVersion.objects.count() == 1

        self.r1.items.clear()
        mixed = self.row_for()
        assert mixed["occurrences"] == 1 and mixed["approved_occurrences"] == 5
        assert mixed["source_id"] == self.r1.pk
        child = next(child for child in self.row_for(nearby.description)["related"] if child["key"] == row["key"])
        assert child["occurrences"] == 1 and child["approved_occurrences"] == 5
        repaired = self.confirm(payload(mixed, [self.pko.pk]), 200)
        assert repaired["applied"] == 1 and repaired["confirmed_keys"] == [row["key"]]

    def test_partial_approval_keeps_only_the_conflicting_override_pending(self):
        self.foreign.items.add(self.olive)
        ImportItemNameOverride.objects.create(import_item=self.foreign, item_ids=[self.olive.pk])
        row = self.row_for()
        result = self.confirm(payload(row, [self.pko.pk]), 201)
        assert result["applied"] == 2 and result["overridden"] == result["pending_records"] == 1
        assert result["confirmed_keys"] == []
        pending = self.row_for()
        assert pending["mixed"] and pending["source_id"] == self.foreign.pk
        assert pending["occurrences"] == 1 and pending["approved_occurrences"] == 2
        assert self.links(self.foreign) == [self.olive.pk]

    def test_confirm_six_similar_records_removes_both_groups_and_their_actionable_children(self):
        variant = DESC + " "
        related = [self.item(self.lic, serial, HSN, variant, "1") for serial in range(24, 27)]
        row = self.row_for()
        child = next(entry for entry in row["related"] if entry["description"] == variant)
        result = self.confirm({**payload(row, [self.pko.pk]), "candidates": [payload(child, [])]}, 201)
        assert result["applied"] == 6 and result["unchanged"] == 0
        assert set(result["affected_record_ids"]) == {item.pk for item in [self.r1, self.r2, self.foreign, *related]}
        completed = {row["key"], child["key"]}
        assert set(result["confirmed_keys"]) == completed
        for pending in self.read()["rows"]:
            assert pending["key"] not in completed
            assert not completed.intersection(entry["key"] for entry in pending["related"])
        assert ImportItemMappingApprovalVersion.objects.count() == 2

    def test_explicit_confirmation_expands_existing_hsn_chapter_history(self):
        prior = self.item(self.lic, 98, "25010000", "Existing product wording", "1")
        prior.items.set([self.pko])
        row = self.row_for()
        assert dm._chapters([self.pko.pk], [])[self.pko.pk] == {"25"}
        result = self.confirm(payload(row, [self.pko.pk]), 201)
        assert result["conflicts"] == 0
        assert self.links(prior) == self.links(self.r1) == [self.pko.pk]
        assert dm._chapters([self.pko.pk], [])[self.pko.pk] == {"25", HSN[:2]}

    def test_confirmation_adds_missing_sion_and_preserves_existing_norms(self):
        incompatible = SionNormClassModel.objects.create(
            head_norm=self.sion.head_norm, norm_class="PI-OTHER", is_active=True,
        )
        self.pko.norms.set([incompatible])
        self.r1.items.set([self.pko])
        response = self.confirm(payload(self.row_for(), [self.pko.pk]), 201)
        assert response["added_sions"] == [self.sion.norm_class]
        assert self.links(self.r1) == self.links(self.foreign) == [self.pko.pk]
        assert set(self.pko.norms.values_list("pk", flat=True)) == {incompatible.pk, self.sion.pk}

    def test_grouping_requires_explicit_confirmation_and_rejects_a_different_hsn_atomically(self):
        same_hsn = self.item(self.lic, 23, HSN, "PALM KERNEL OIL ", "1")
        row = self.row_for()
        nearby = next(entry for entry in row["related"] if entry["description"] == same_hsn.description)
        incompatible = next(entry for entry in row["related"] if entry["hsn"] != HSN)
        body = {**payload(row, [self.pko.pk]), "candidates": [payload(nearby, []), payload(incompatible, [])]}
        self.confirm(body, 400)
        assert not ImportItemMappingApproval.objects.exists()
        assert self.links(self.r1) == self.links(same_hsn) == []
        result = self.confirm({**body, "candidates": [payload(nearby, [])]}, 201)
        assert set(result["confirmed_keys"]) == {row["key"], nearby["key"]}
        assert self.links(self.r1) == self.links(same_hsn) == [self.pko.pk]
        assert self.links(self.diff_hsn) == []

    def test_description_and_hsn_reapproval_preserves_original_history_and_other_licences(self):
        created = self.confirm(payload(self.row_for(), [self.pko.pk]), 201)
        original_id = created["approval"]["id"]
        before_edit = self.row_for(self.diff_desc.description)
        self.diff_desc.description = "Palm Kernel Oil Pressed"
        self.diff_desc.save(update_fields=["description"])
        self.confirm(payload(before_edit, [self.pko.pk]), 409)

        self.r1.description = self.diff_desc.description
        self.r1.save(update_fields=["description"])
        first = self.row_for(self.r1.description)
        assert first["reapproval"] and first["source_id"] == self.r1.pk
        assert self.links(self.r1) == []
        assert self.links(self.r2) == self.links(self.foreign) == [self.pko.pk]
        self.confirm(payload(first, [self.olive.pk]), 201)

        self.r1.hs_code = self.diff_hsn.hs_code
        self.r1.save(update_fields=["hs_code"])
        second = self.row_for(self.r1.description, self.diff_hsn.hs_code.hs_code)
        assert second["reapproval"] and second["source_revision"] == 2
        result = self.confirm(payload(second, [self.pko.pk]), 201)
        assert self.links(self.r1) == [self.pko.pk]
        assert result["reapproved_ids"] == [self.r1.pk]
        assert ImportItemMappingApprovalVersion.objects.filter(approval_id=original_id, version=1).exists()
        audits = list(ProductIntelAuditEvent.objects.filter(action="import_item_approval_invalidated").order_by("pk"))
        assert len(audits) == 2
        assert audits[0].detail["previous_approval_id"] == original_id
        assert audits[1].detail["current"]["hsn_code"] == self.diff_hsn.hs_code.hs_code
        with self.captureOnCommitCallbacks(execute=True):
            future = self.item(self.other, 29, second["hsn"], second["description"], "1")
        assert self.links(future) == [self.pko.pk]

    def test_one_explicit_group_confirmation_reapproves_reviewed_exact_sources(self):
        self.confirm(payload(self.row_for(), [self.pko.pk]), 201)
        for source in (self.r1, self.foreign):
            source.description = self.diff_desc.description
            source.save(update_fields=["description"])
        pending = self.row_for(self.diff_desc.description)
        assert {entry["id"] for entry in pending["reapproval_sources"]} == {self.r1.pk, self.foreign.pk}
        result = self.confirm(payload(pending, [self.olive.pk]), 201)
        assert set(result["reapproved_ids"]) == {self.r1.pk, self.foreign.pk}
        assert pending["key"] in result["confirmed_keys"]
        assert self.links(self.r1) == self.links(self.foreign) == [self.olive.pk]
        assert self.links(self.r2) == [self.pko.pk]

    @patch("apps.license.services.replan_requests._publish_replans")
    def test_bulk_approval_advances_only_affected_licences_and_coalesces_dispatch(self, publish):
        from apps.license.models import LicenseReplanRequest

        prior = {}
        for licence in self.licences:
            licence.refresh_from_db()
            prior[licence.pk] = licence.planning_source_revision
        with self.captureOnCommitCallbacks(execute=True):
            result = self.confirm(payload(self.row_for(), [self.pko.pk]), 201)
        requests = list(LicenseReplanRequest.objects.filter(
            license_id__in=prior, source_pk=str(result["mapping_change"]), source_model="license.MappingChange",
        ))
        assert len(requests) == 2
        publish.assert_called_once()
        assert set(publish.call_args.args[0]) == {request.pk for request in requests}
        assert all(request.source_revision == prior[request.license_id] + 1 for request in requests)

    def test_legacy_link_snapshot_carries_only_the_unchanged_preexisting_rows(self):
        variant = self.item(self.lic, 25, HSN, "PALM KERNEL OIL ", "1")
        unassigned = self.item(self.lic, 26, HSN, "palm kernel oil.", "1")
        variant.items.set([self.pko])
        key = approval.dm.description_key(DESC)
        decision = ImportItemMappingApproval.objects.create(
            description=DESC, description_key=key, key_hash=approval.dm.key_hash(key), hsn_code=HSN,
            item=self.pko, status=ImportItemMappingApproval.USER_APPROVED,
        )
        version = ImportItemMappingApprovalVersion.objects.create(approval=decision, version=1, action="CREATE", item_id=self.pko.pk)
        migration = import_module("apps.license.migrations.0071_preserve_legacy_approval_applicability")
        migration.preserve_legacy_links(apps, SimpleNamespace(connection=connection))
        variant.refresh_from_db()
        assert variant.legacy_mapping_version_id == version.pk
        assert approval.valid_coverage([variant])[variant.pk].pk == decision.pk
        assert unassigned.pk not in approval.valid_coverage([unassigned])
        assert not any(row["description"] == variant.description for row in self.read()["rows"])
        with self.captureOnCommitCallbacks(execute=True):
            future = self.item(self.other, 27, HSN, variant.description, "1")
        assert self.links(future) == []
        variant.description = "Palm kernel oil"
        variant.save(update_fields=["description"])
        assert variant.mapping_reapproval_required and variant.legacy_mapping_version_id is None
        assert self.links(variant) == []


class SimultaneousApprovalTests(TransactionTestCase):
    item = IntelligenceFixture.item

    @patch("apps.license.services.replan_requests._publish_replans")
    def test_simultaneous_different_item_names_cannot_create_competing_approvals(self, publish):
        IntelligenceFixture.setUp(self)
        self.user = get_user_model().objects.create_user(username="mapping-race")
        source = self.item(self.licences[0], 1, HSN, DESC, "1")
        barrier = Barrier(2)

        def submit(name_id):
            try:
                barrier.wait(timeout=5)
                return approval.approve(
                    description=DESC, hsn=HSN, item_ids=[name_id], user=self.user, expected_version=0,
                    source=approval.A.MAPPING_WORKSPACE, workspace_source=(source.pk, source.mapping_source_revision),
                )["action"]
            except approval.ApprovalConcurrencyError:
                return "STALE"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            result = sorted(executor.map(submit, (self.milk.pk, self.sugar.pk)))
        assert result == ["CREATE", "STALE"]
        assert ImportItemMappingApproval.objects.count() == ImportItemMappingApprovalVersion.objects.count() == 1
