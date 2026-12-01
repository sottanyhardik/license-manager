"""Rule search selects source records while approvals retain exact identities."""
from datetime import timedelta
from decimal import Decimal
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.models import ItemNameModel, SionNormClassModel
from apps.license.models import (
    ImportItemMappingApproval,
    ImportItemMappingApprovalVersion,
    LicenseExportItemModel,
    LicenseImportItemsModel,
    ProductIntelAuditEvent,
)
from apps.license.services.product_intelligence import import_item_approval as ia
from apps.license.tests.test_import_item_mapping_approval import DESC, HSN, ApprovalFixture

ROOT = "/api/item-pivot/matching/item-name-mapping/import/rule-bulk/"
SEARCH = ROOT + "search/"
APPLY = ROOT + "apply/"


def condition(value, operator="contains"):
    return {"operator": operator, "value": value}


class RuleBulkMappingTests(ApprovalFixture):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def search(self, *conditions, hsns=(), logic="and"):
        response = self.client.post(SEARCH, {"logic": logic, "conditions": list(conditions), "hsns": list(hsns)}, format="json")
        assert response.status_code == 200, response.content
        return response.json()

    def request(self, results, ids=(), *, excluded_ids=(), mode="selected", item=None):
        return {
            "snapshot": results["snapshot"], "mode": mode, "ids": list(ids),
            "excluded_ids": list(excluded_ids), "item_id": (item or self.pko).pk, "request_id": str(uuid4()),
        }

    def apply(self, payload):
        from apps.license.tasks import run_rule_bulk_mapping

        with patch.object(run_rule_bulk_mapping, "apply_async") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(APPLY, payload, format="json")
        assert response.status_code in (200, 202), response.content
        if response.status_code == 202:
            published = enqueue.call_args.kwargs
            assert published["retry"] is False
            assert response.json()["status"] == "QUEUED"
            run_rule_bulk_mapping.run(*published["args"])
            response = self.client.get(APPLY, {"request_id": payload["request_id"]})
            assert response.status_code == 200, response.content
        else:
            enqueue.assert_not_called()
        result = response.json()
        assert result["status"] == "COMPLETED", result
        return result

    @staticmethod
    def ids(results):
        return {row["id"] for row in results["rows"]}

    def test_description_operators_are_case_and_whitespace_insensitive_without_rewriting(self):
        spaced = self.item(self.lic, 20, HSN, "  Palm\tKernel  Oil  ", "1")
        originals = set(LicenseImportItemsModel.objects.values_list("pk", "description"))
        exact_ids = {self.r1.pk, self.r2.pk, self.foreign.pk, self.diff_hsn.pk, self.no_hsn.pk, spaced.pk}
        assert self.ids(self.search(condition(" palm   kernel Oil ", "equals"))) == exact_ids
        assert self.ids(self.search(condition("PALM KERNEL", "starts_with"))) == exact_ids | {self.diff_desc.pk}
        assert self.ids(self.search(condition("oil", "ends_with"))) == exact_ids
        assert self.ids(self.search(condition("refined", "not_contains"), hsns=[HSN])) == {
            self.r1.pk, self.r2.pk, self.foreign.pk, spaced.pk,
        }
        assert self.ids(self.search(condition("kERNeL"))) == exact_ids | {self.diff_desc.pk}
        assert set(LicenseImportItemsModel.objects.values_list("pk", "description")) == originals
        assert not ImportItemMappingApproval.objects.exists()

    def test_description_and_or_and_hsn_or_use_the_same_server_results(self):
        first = self.item(self.lic, 20, "03901200", "HDPE FILM GRADE GRANULES", "1")
        second = self.item(self.lic, 21, "03901100", "GRANULES HDPE FILM GRADE", "1")
        wrong_hsn = self.item(self.lic, 22, "39901100", "HDPE FILM GRADE GRANULES", "1")
        wrong_grade = self.item(self.lic, 23, "03901200", "HDPE INJECTION GRANULES", "1")
        recycled = self.item(self.lic, 24, "03901100", "Recycled polymer", "1")
        codes = ("03901200", "03901100")
        results = self.search(condition("hdpe"), condition("granules"), condition("film grade"), hsns=codes)
        assert self.ids(results) == {first.pk, second.pk}
        assert {row["hsn"] for row in results["rows"]} == set(codes)
        assert self.ids(self.search(condition("film grade"), condition("recycled"), hsns=codes, logic="or")) == {
            first.pk, second.pk, recycled.pk,
        }
        assert self.ids(self.search(hsns=codes)) == {first.pk, second.pk, wrong_grade.pk, recycled.pk}
        assert wrong_hsn.pk not in self.ids(results)
        empty = self.search(condition("no such test product"))
        assert empty["total"] == 0 and empty["rows"] == []

    def test_excludes_any_hsn_prefix_and_combines_with_negative_description(self):
        excluded_a = self.item(self.lic, 100, "76071190", "Foil", "1")
        excluded_b = self.item(self.lic, 101, "03901200", "Foil", "1")
        included = self.item(self.lic, 102, "80010000", "Foil", "1")
        excluded_description = self.item(self.lic, 103, "80010000", "REGRIND foil", "1")
        response = self.client.post(SEARCH, {
            "logic": "and", "conditions": [condition("foil"), condition("regrind", "not_contains")],
            "hsns": ["7607", "0390"], "hsn_operator": "not_starts_with",
        }, format="json")
        assert response.status_code == 200, response.content
        assert self.ids(response.json()) == {included.pk}
        assert all(self.links(row) == [] for row in (excluded_a, excluded_b, included, excluded_description))

    def test_invalid_rules_and_approval_permissions(self):
        for payload in (
            {"logic": "and", "conditions": [], "hsns": []},
            {"logic": "and", "conditions": [], "hsns": [39012000]},
            {"logic": "and", "conditions": [], "hsns": ["not an HSN"]},
            {"logic": "and", "conditions": [condition("x", "regex")], "hsns": []},
        ):
            response = self.client.post(SEARCH, payload, format="json")
            assert response.status_code == 400, response.content
        self.viewer.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
        self.client.force_authenticate(self.viewer)
        results = self.search(condition(DESC), hsns=[HSN])
        assert results["can_apply"] is False
        response = self.client.post(APPLY, self.request(results, [self.r1.pk]), format="json")
        assert response.status_code == 403

    def test_exact_propagation_duplicate_retry_future_inheritance_and_finances(self):
        boe = BillOfEntryModel.objects.create(bill_of_entry_number="RULE-BULK-BOE")
        detail = RowDetails.objects.create(
            bill_of_entry=boe, sr_number=self.r1, qty=Decimal("3"), cif_fc=Decimal("50"), cif_inr=Decimal("2000"),
        )
        allotment = AllotmentModel.objects.create(company=self.company, item_name="Rule bulk allocation")
        allocation = AllotmentItems.objects.create(
            allotment=allotment, item=self.foreign, qty=Decimal("2"), cif_fc=Decimal("15"), cif_inr=Decimal("600"),
        )
        original = self.financials()
        amounts = [(entry.qty, entry.cif_fc, entry.cif_inr) for entry in (detail, allocation)]
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        assert results["total"] == 3
        assert {row["duplicate_count"] for row in results["rows"]} == {3}
        assert all(row["status"] == "PENDING" for row in results["rows"])
        request = self.request(results, [self.r1.pk])
        result = self.apply(request)
        expected = {self.r1.pk, self.r2.pk, self.foreign.pk}
        assert set(result["updated_ids"]) == expected
        assert set(result["approved_ids"]) == expected
        assert result["excluded"] == result["failed"] == []
        assert self.apply(request) == result
        status = self.client.get(APPLY, {"request_id": request["request_id"]})
        assert status.status_code == 200
        assert status.json() == result
        changed_request = self.client.post(APPLY, {**request, "item_id": self.olive.pk}, format="json")
        assert changed_request.status_code in (400, 409)
        assert ImportItemMappingApprovalVersion.objects.count() == 1
        assert self.links(self.diff_hsn) == self.links(self.diff_desc) == self.links(self.no_hsn) == []
        assert self.financials() == original
        for entry, before in zip((detail, allocation), amounts, strict=True):
            entry.refresh_from_db()
            assert (entry.qty, entry.cif_fc, entry.cif_inr) == before
        assert ProductIntelAuditEvent.objects.filter(action="import_item_approval", user=self.user).count() == 1
        with self.captureOnCommitCallbacks(execute=True):
            future = self.item(self.other, 20, HSN, DESC, "1")
            near = self.item(self.other, 21, HSN, DESC.lower(), "1")
        assert self.links(future) == [self.pko.pk]
        assert self.links(near) == []

    def test_item_name_master_search_and_bulk_confirmation_share_the_selected_id(self):
        master = "/api/masters/item-names/"
        ItemNameModel.objects.bulk_create([
            ItemNameModel(name=name, is_active=True)
            for name in ["PP", "SODA ASH", "MILK POWDER", *[f"OLIVE OIL TEST GRADE {i}" for i in range(201)]]
        ], ignore_conflicts=True)
        for query, label in (("PP", "PP"), ("soda ash", "SODA ASH"), ("mIlK", "MILK POWDER"), ("olive oi", "OLIVE OIL")):
            response = self.client.get(master, {"name": query, "is_active": "true", "page_size": 200})
            assert response.status_code == 200, response.content
            assert label in {row["name"] for row in response.json()["results"]}
        page = self.client.get(master, {"name": "OLIVE OIL", "is_active": "true", "page_size": 200}).json()
        assert page["count"] == 202 and page["next"]
        next_page = self.client.get(master, {"name": "OLIVE OIL", "is_active": "true", "page_size": 200, "page": 2}).json()
        assert len(next_page["results"]) == 2 and not next_page["next"]
        missing = self.client.get(master, {"name": "ZXY unknown item", "is_active": "true"}).json()
        assert missing["results"] == []
        selected_id = next(row["id"] for row in page["results"] if row["name"] == "OLIVE OIL")
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        result = self.apply({**self.request(results, mode="all"), "item_id": selected_id})
        assert set(result["updated_ids"]) == {self.r1.pk, self.r2.pk, self.foreign.pk}
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == [selected_id]
        assert ImportItemMappingApproval.objects.get().item_id == selected_id

    def test_bulk_confirmation_applies_multiple_item_names(self):
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        request = self.request(results, mode="all")
        request.pop("item_id")
        request["item_ids"] = [self.olive.pk, self.pko.pk]
        result = self.apply(request)
        names = sorted(request["item_ids"])
        assert set(result["updated_ids"]) == {self.r1.pk, self.r2.pk, self.foreign.pk}
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == names
        assert ImportItemMappingApproval.objects.get().approved_item_ids == names

    def test_conflicting_approval_is_protected_in_partial_update(self):
        self.approve(self.olive)
        results = self.search(condition(DESC), hsns=[HSN])
        assert results["total"] == 1 and self.ids(results) == {self.diff_desc.pk}
        self.r1.items.clear()
        results = self.search(condition(DESC), hsns=[HSN])
        drifted = next(row for row in results["rows"] if row["id"] == self.r1.pk)
        assert drifted["status"] == "CONFLICT" and drifted["items"] == []
        assert drifted["approved_items"] == [{"id": self.olive.pk, "name": self.olive.name}]
        result = self.apply(self.request(results, mode="all"))
        assert result["updated_ids"] == [self.diff_desc.pk]
        assert {row["id"] for row in result["excluded"]} == {self.r1.pk}
        assert result["failed"] == []
        assert self.links(self.r1) == []
        assert self.links(self.r2) == self.links(self.foreign) == [self.olive.pk]
        assert self.links(self.diff_desc) == [self.pko.pk]

    def test_approved_same_item_remains_unchanged_without_new_history(self):
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        self.approve(self.pko)
        assert self.search(condition(DESC, "equals"), hsns=[HSN])["total"] == 0
        result = self.apply(self.request(results, mode="all"))
        assert set(result["unchanged_ids"]) == self.ids(results)
        assert result["updated_ids"] == result["excluded"] == result["failed"] == []
        assert ImportItemMappingApprovalVersion.objects.count() == 1

    def test_deselection_blocks_propagation_to_another_record_in_its_group(self):
        results = self.search(condition(DESC), hsns=[HSN])
        result = self.apply(self.request(results, mode="all", excluded_ids=[self.foreign.pk]))
        assert result["updated_ids"] == [self.diff_desc.pk]
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == []

    def test_approved_exclusion_leaves_existing_link_and_allows_pending_sibling(self):
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        self.approve(self.pko)
        self.r1.items.clear()
        result = self.apply(self.request(results, mode="all", excluded_ids=[self.foreign.pk]))
        assert result["updated_ids"] == [self.r1.pk]
        assert result["excluded"] == []
        assert self.links(self.r1) == self.links(self.foreign) == [self.pko.pk]
        assert ImportItemMappingApprovalVersion.objects.count() == 1

    def test_source_hsn_change_excludes_stale_selection_independently(self):
        results = self.search(condition(DESC), hsns=[HSN])
        self.r1.hs_code = self.diff_hsn.hs_code
        self.r1.save(update_fields=["hs_code"])
        result = self.apply(self.request(results, [self.r1.pk, self.diff_desc.pk]))
        assert result["updated_ids"] == [self.diff_desc.pk]
        assert {row["id"] for row in result["excluded"]} == {self.r1.pk}
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == []
        assert self.links(self.diff_hsn) == []

    def test_unreviewed_ids_cannot_extend_the_approved_scope(self):
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        forged = self.request(results, [self.diff_hsn.pk, self.diff_desc.pk])
        response = self.client.post(APPLY, forged, format="json")
        assert response.status_code in (200, 400, 409), response.content
        if response.status_code == 200:
            result = response.json()
            assert result["updated_ids"] == []
            assert {entry["id"] for entry in result["excluded"]} == {self.diff_hsn.pk, self.diff_desc.pk}
        assert not ImportItemMappingApproval.objects.exists()
        assert self.links(self.diff_hsn) == self.links(self.diff_desc) == []

    def test_description_only_search_does_not_approve_records_with_missing_hsn(self):
        results = self.search(condition(DESC, "equals"))
        assert self.no_hsn.pk in self.ids(results)
        result = self.apply(self.request(results, [self.no_hsn.pk]))
        assert result["updated_ids"] == result["failed"] == []
        assert {entry["id"] for entry in result["excluded"]} == {self.no_hsn.pk}
        assert not ImportItemMappingApproval.objects.exists()
        assert self.links(self.no_hsn) == self.links(self.r1) == []

    def test_failed_identity_rolls_back_while_other_identity_commits(self):
        results = self.search(condition(DESC), hsns=[HSN])
        real_approve = ia.approve

        def fail_after_write(**kwargs):
            result = real_approve(**kwargs)
            if kwargs["description"] == DESC:
                raise RuntimeError("Test error after approval service write")
            return result

        with patch.object(ia, "approve", side_effect=fail_after_write):
            result = self.apply(self.request(results, mode="all"))
        assert result["updated_ids"] == [self.diff_desc.pk]
        assert {entry["id"] for entry in result["failed"]} == {self.r1.pk, self.r2.pk, self.foreign.pk}
        assert result["excluded"] == []
        assert ImportItemMappingApproval.objects.values_list("description", flat=True).get() == self.diff_desc.description
        assert ImportItemMappingApprovalVersion.objects.count() == 1
        assert self.links(self.r1) == self.links(self.r2) == self.links(self.foreign) == []
        assert self.links(self.diff_desc) == [self.pko.pk]

    def test_active_norm_filter_limits_review_and_retains_exact_siblings(self):
        other_norm = SionNormClassModel.objects.create(
            head_norm=self.sion.head_norm, norm_class="PI-INACT", is_active=False,
        )
        LicenseExportItemModel.objects.filter(license=self.other).update(norm_class=other_norm)
        self.pko.norms.add(other_norm)
        rule = {"logic": "and", "conditions": [], "hsns": [], "norms": [self.sion.norm_class]}
        response = self.client.post(SEARCH, rule, format="json")
        assert response.status_code == 200, response.content
        results = response.json()
        assert self.ids(results) == {self.r1.pk, self.r2.pk, self.diff_desc.pk, self.no_hsn.pk}
        inactive = self.client.post(SEARCH, {**rule, "norms": [other_norm.norm_class]}, format="json")
        assert inactive.json()["total"] == 0
        result = self.apply(self.request(results, [self.r1.pk]))
        assert set(result["updated_ids"]) == {self.r1.pk, self.r2.pk, self.foreign.pk}

    def test_norm_change_after_review_excludes_the_selected_group(self):
        rule = {"logic": "and", "conditions": [condition(DESC, "equals")], "hsns": [HSN], "norms": [self.sion.norm_class]}
        results = self.client.post(SEARCH, rule, format="json").json()
        self.sion.is_active = False
        self.sion.save(update_fields=["is_active"])
        result = self.apply(self.request(results, [self.r1.pk]))
        assert result["updated_ids"] == []
        assert {entry["id"] for entry in result["excluded"]} == {self.r1.pk}

    def test_sion_difference_remains_visible_and_blocks_only_the_incompatible_record(self):
        incompatible = SionNormClassModel.objects.create(
            head_norm=self.sion.head_norm, norm_class="PI-OTHER", is_active=True,
        )
        LicenseExportItemModel.objects.filter(license=self.other).update(norm_class=incompatible)
        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        assert {tuple(row["sions"]) for row in results["rows"]} == {(self.sion.norm_class,), (incompatible.norm_class,)}
        result = self.apply(self.request(results, mode="all"))
        assert set(result["updated_ids"]) == {self.r1.pk, self.r2.pk}
        assert {row["id"] for row in result["excluded"]} == {self.foreign.pk}
        assert self.links(self.foreign) == []

    def test_search_paginates_thousands_and_keeps_query_count_bounded(self):
        description = "Benchmark Polymer Granules Film Grade"
        LicenseImportItemsModel.objects.bulk_create([
            LicenseImportItemsModel(license_id=self.lic.pk, hs_code_id=self.r1.hs_code_id,
                                    serial_number=serial, description=description)
            for serial in range(100, 2600)
        ], batch_size=500)
        with CaptureQueriesContext(connection) as initial_queries:
            started = perf_counter()
            results = self.search(condition("polymer"), condition("film grade"), hsns=[HSN])
            initial_ms = 1000 * (perf_counter() - started)
        with CaptureQueriesContext(connection) as page_queries:
            started = perf_counter()
            response = self.client.get(SEARCH, {"snapshot": results["snapshot"], "offset": 50})
            page_ms = 1000 * (perf_counter() - started)
        assert response.status_code == 200, response.content
        next_page = response.json()
        assert results["total"] == next_page["total"] == 2500
        assert len(results["rows"]) == len(next_page["rows"]) == 50
        assert self.ids(results).isdisjoint(self.ids(next_page))
        assert max(len(initial_queries), len(page_queries)) <= 25
        with CaptureQueriesContext(connection) as write_queries:
            started = perf_counter()
            result = self.apply(self.request(results, mode="all"))
            write_ms = 1000 * (perf_counter() - started)
        assert len(result["updated_ids"]) == len(result["approved_ids"]) == 2500
        assert result["excluded"] == result["failed"] == []
        assert ImportItemMappingApprovalVersion.objects.count() == 1
        print(f"2,500 records: search {initial_ms:.1f} ms ({len(initial_queries)} queries); "
              f"next page {page_ms:.1f} ms ({len(page_queries)} queries); "
              f"apply {write_ms:.1f} ms ({len(write_queries)} queries)")

    def test_queued_job_replay_does_not_duplicate_approvals(self):
        from apps.license.services.product_intelligence.rule_bulk_mapping import run

        target_ids = {
            row.pk for row in LicenseImportItemsModel.objects.bulk_create([
                LicenseImportItemsModel(license_id=self.lic.pk, hs_code_id=self.r1.hs_code_id,
                                        serial_number=index, description=f"Queued polymer grade {index}")
                for index in range(100, 176)
            ])
        }
        results = self.search(condition("queued polymer"), hsns=[HSN])
        request = self.request(results, mode="all")
        with patch("apps.license.tasks.run_rule_bulk_mapping.apply_async") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(APPLY, request, format="json")
            assert response.status_code == 202, response.content
            assert response.json()["status"] in {"QUEUED", "PROCESSING"}
            assert response.json()["updated_ids"] == []
            assert not ImportItemMappingApproval.objects.exists()
            enqueue.assert_called_once()
            worker_args = enqueue.call_args.kwargs["args"]
        started = perf_counter()
        run(*worker_args)
        duration = 1000 * (perf_counter() - started)
        completed = self.client.get(APPLY, {"request_id": request["request_id"]})
        assert completed.status_code == 200, completed.content
        result = completed.json()
        assert result["status"] == "COMPLETED"
        assert result["completed_batches"] == result["batch_count"] == 8
        assert set(result["updated_ids"]) == target_ids
        assert ImportItemMappingApprovalVersion.objects.count() == len(target_ids)
        run(*worker_args)
        assert self.apply(request) == result
        assert ImportItemMappingApprovalVersion.objects.count() == len(target_ids)
        print(f"{len(target_ids)} distinct identities: queued worker apply {duration:.1f} ms")

    def test_status_recovers_an_unpublished_job_without_duplicate_publication(self):
        from apps.license.services.product_intelligence.rule_bulk_mapping import AUDIT_ACTION
        from apps.license.tasks import run_rule_bulk_mapping

        results = self.search(condition(DESC, "equals"), hsns=[HSN])
        request = self.request(results, [self.r1.pk])
        with patch.object(run_rule_bulk_mapping, "apply_async") as publish:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(APPLY, request, format="json")
            assert response.status_code == 202
            assert not ImportItemMappingApproval.objects.exists()
            event = ProductIntelAuditEvent.objects.get(action=AUDIT_ACTION, detail__request_id=request["request_id"])
            marker = f"rule-bulk-dispatch:{event.pk}:{request['request_id']}"
            assert cache.get(marker) == "published"
            cache.delete(marker)
            ProductIntelAuditEvent.objects.filter(pk=event.pk).update(created_on=timezone.now() - timedelta(minutes=1))
            for _ in range(2):
                with self.captureOnCommitCallbacks(execute=True):
                    receipt = self.client.get(APPLY, {"request_id": request["request_id"]})
                assert receipt.json()["status"] == "QUEUED"
            assert publish.call_count == 2
            assert cache.get(marker) == "published"
        run_rule_bulk_mapping.run(event.pk)
        assert self.links(self.r1) == [self.pko.pk]

    def test_batch_checkpoint_preserves_first_ten_when_second_batch_rolls_back(self):
        from apps.license.services.product_intelligence import rule_bulk_mapping

        records = LicenseImportItemsModel.objects.bulk_create([
            LicenseImportItemsModel(license=self.lic, hs_code=self.r1.hs_code,
                                    serial_number=100 + index, description=f"Batch checkpoint {index:02d}")
            for index in range(11)
        ])
        results = self.search(condition("Batch checkpoint"), hsns=[HSN])
        request = self.request(results, mode="all")
        with patch("apps.license.tasks.run_rule_bulk_mapping.apply_async") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                queued = self.client.post(APPLY, request, format="json")
            assert queued.status_code == 202 and queued.json()["batch_count"] == 2
            worker_args = enqueue.call_args.kwargs["args"]
        execute = rule_bulk_mapping._execute

        def fail_second(work, user, result):
            execute(work, user, result)
            if result["completed_batches"] == 1:
                progress = self.client.get(APPLY, {"request_id": request["request_id"]}).json()
                assert progress["completed_batches"] == 1
                assert len(progress["updated_ids"]) == 10
                raise RuntimeError("Second batch interrupted after writes")

        with patch.object(rule_bulk_mapping, "_execute", side_effect=fail_second) as execute_batch:
            outcome = rule_bulk_mapping.run(*worker_args)
        assert [len(call.args[0]["selected"]) for call in execute_batch.call_args_list] == [10, 1]
        assert outcome["status"] == "FAILED"
        assert outcome["completed_batches"] == 1
        assert set(outcome["updated_ids"]) == {record.pk for record in records[:10]}
        assert [entry["id"] for entry in outcome["failed"]] == [records[-1].pk]
        assert ImportItemMappingApprovalVersion.objects.count() == 10
        assert self.links(records[-1]) == []
