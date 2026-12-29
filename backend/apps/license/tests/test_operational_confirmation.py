from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.allotment.api.serializers import AllotmentSerializer
from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.api.serializers import BillOfEntrySerializer
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.bill_of_entry.services.boe_service import hide_boe, restore_boe
from apps.license.models import ImportItemMappingApproval, ProductIdentificationConfirmation
from apps.license.services.product_intelligence import import_item_approval as approvals, operational_confirmation as operations
from apps.license.services.product_intelligence.mapping_workspace import PENDING_COUNT_KEY
from apps.license.tests.test_item_pivot_intelligence import IntelligenceFixture


class OperationalConfirmationTests(IntelligenceFixture):
    def setUp(self):
        super().setUp()
        cache.delete(PENDING_COUNT_KEY)  # Redis outlives the test run
        self.user = get_user_model().objects.create_user(username="operations")
        self.description = "Exact cane sugar"
        self.hsn = "17019990"
        self.source = self.item(self.licences[0], 1, self.hsn, self.description, "100")
        self.boe = BillOfEntryModel.objects.create(bill_of_entry_number="BOE-OPS-1", bill_of_entry_date=date(2026, 11, 21))
        self.allotment = AllotmentModel.objects.create(company=self.company, item_name="Original Allotment Name")
        values = {"qty": Decimal("2.5"), "cif_inr": Decimal("100.25"), "cif_fc": Decimal("9.75")}
        self.boe_line = RowDetails.objects.create(bill_of_entry=self.boe, sr_number=self.source, **values)
        self.allotment_line = AllotmentItems.objects.create(allotment=self.allotment, item=self.source, **values)

    def approve(self, source=None):
        source = source or self.source
        decisions = approvals.coverage([source])
        with self.captureOnCommitCallbacks(execute=True):  # drops the cached pending count, as in production
            return approvals.approve(
                description=source.description, hsn=self.hsn, item_ids=[self.sugar.pk], user=self.user,
                source=ImportItemMappingApproval.MAPPING_WORKSPACE,
                expected_version=decisions[source.pk].version if source.pk in decisions else 0,
                workspace_source=(source.pk, source.mapping_source_revision),
            )

    def queued(self, kind, **kwargs):
        result = operations.pending_rows(kind, **kwargs)
        self.assertEqual(result["total"], 1)
        return result["rows"][0]

    def confirm(self, kind, row):
        return operations.confirm(
            kind, row_id=row["id"], approval_id=row["approval_id"], approval_version=row["approval_version"],
            document_id=row["document_id"], import_item_id=row["import_item_id"], source_revision=row["source_revision"],
            user=self.user,
        )

    def test_approval_display_separate_confirmations_and_financials(self):
        assert self.queued("boe", q="BOE-OPS-1")["status"] == "NEEDS_MAPPING"
        assert self.queued("allotment", q=str(self.allotment.pk))["status"] == "NEEDS_MAPPING"
        self.approve()
        names = [{"id": self.sugar.pk, "name": self.sugar.name}]
        assert BillOfEntrySerializer(self.boe).data["item_details"][0]["approved_item_names"] == names
        assert BillOfEntrySerializer([self.boe], many=True).data[0]["item_details"][0]["approved_item_names"] == names
        assert AllotmentSerializer(self.allotment).data["allotment_details"][0]["approved_item_names"] == names
        assert AllotmentSerializer([self.allotment], many=True).data[0]["allotment_details"][0]["approved_item_names"] == names
        self.assertEqual(operations.pending_count("boe"), 1)
        self.assertEqual(operations.pending_count("allotment"), 1)
        boe_row = self.queued("boe")
        assert boe_row["description"] == self.description
        assert boe_row["items"] == names
        assert self.confirm("boe", boe_row)["row"]["status"] == "CONFIRMED"
        assert self.confirm("boe", boe_row)["action"] == "UNCHANGED"
        self.assertEqual(operations.pending_count("boe"), 0)
        self.assertEqual(operations.pending_count("allotment"), 1)
        allotment_row = self.queued("allotment")
        assert allotment_row["description"] == self.description
        assert allotment_row["items"] == names
        assert self.confirm("allotment", allotment_row)["row"]["status"] == "CONFIRMED"
        assert self.confirm("allotment", allotment_row)["action"] == "UNCHANGED"
        self.assertEqual(operations.pending_count("allotment"), 0)
        self.assertEqual(operations.pending_rows("allotment")["rows"], [])
        self.assertEqual(ImportItemMappingApproval.objects.count(), 1)
        self.assertEqual(ProductIdentificationConfirmation.objects.filter(confirmed_by=self.user).count(), 2)
        for line in (self.boe_line, self.allotment_line):
            line.refresh_from_db()
            assert (line.qty, line.cif_inr, line.cif_fc) == (Decimal("2.5"), Decimal("100.25"), Decimal("9.75"))

    def test_genuinely_hidden_boe_is_out_of_the_queue_until_restored(self):
        self.approve()
        BillOfEntryModel.objects.filter(pk=self.boe.pk).update(invoice_no="OTH")
        row = self.queued("boe")
        BillOfEntryModel.objects.filter(pk=self.boe.pk).update(invoice_no=None)
        self.boe.refresh_from_db()
        hide_boe(self.boe, user=self.user, reason="Previous licence owner")
        assert operations.pending_count("boe") == 0
        with pytest.raises(operations.OperationalConfirmationConflict):
            self.confirm("boe", row)
        assert not ProductIdentificationConfirmation.objects.exists()
        restore_boe(self.boe, user=self.user, reason="Restored")
        assert self.queued("boe")["id"] == row["id"]

    def test_new_link_inherits_names_and_reassignment_requires_another_confirmation(self):
        self.approve()
        first = self.queued("boe")
        self.confirm("boe", first)
        with self.captureOnCommitCallbacks(execute=True):
            future = self.item(self.licences[1], 1, self.hsn, self.description, "20")
        RowDetails.objects.filter(pk=self.boe_line.pk).update(sr_number=future)
        refreshed = self.queued("boe")
        assert refreshed["import_item_id"] == future.pk
        assert refreshed["items"] == first["items"]
        with pytest.raises(operations.OperationalConfirmationConflict, match="source changed"):
            self.confirm("boe", first)
        assert self.confirm("boe", refreshed)["action"] == "CONFIRMED"
        self.assertEqual(ProductIdentificationConfirmation.objects.count(), 2)

    def test_changed_source_requeues_only_its_confirmations_and_keeps_history(self):
        self.approve()
        first = self.queued("allotment")
        self.confirm("allotment", first)
        with self.captureOnCommitCallbacks(execute=True):
            unchanged = self.item(self.licences[1], 1, self.hsn, self.description, "20")
        AllotmentItems.objects.create(allotment=self.allotment, item=unchanged, qty=Decimal("1"))
        self.confirm("allotment", self.queued("allotment"))

        self.source.description = "Edited cane sugar"
        self.source.save(update_fields={"description"})
        self.source.refresh_from_db()
        changed = self.queued("allotment")
        assert changed["status"] == "NEEDS_MAPPING"
        assert changed["description"] == "Edited cane sugar"
        with pytest.raises(operations.OperationalConfirmationConflict, match="approval changed"):
            self.confirm("allotment", first)
        self.approve()
        replacement = self.queued("allotment")
        assert replacement["items"] == first["items"]
        assert self.confirm("allotment", replacement)["action"] == "CONFIRMED"
        self.assertEqual(ProductIdentificationConfirmation.objects.count(), 3)
        self.assertEqual(operations.pending_count("allotment"), 0)

    def test_missing_source_allotment_cannot_confirm(self):
        AllotmentItems.objects.filter(pk=self.allotment_line.pk).update(item=None)
        row = self.queued("allotment")
        assert row["status"] == "NEEDS_MAPPING" and row["import_item_id"] is None
        with pytest.raises(operations.OperationalConfirmationConflict, match="linked Licence Import Item"):
            self.confirm("allotment", row)


    def test_workspace_get_paginates_and_searches_each_tab(self):
        url = "/api/item-pivot/matching/item-name-mapping/import/approvals/"
        client = APIClient()
        self.user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
        client.force_authenticate(self.user)

        def get(tab, **overrides):
            query = {"view": "workspace", "tab": tab, "q": "", "offset": 0, "limit": 25}
            response = client.get(url, {**query, **overrides})
            assert response.status_code == 200, response.content
            return response.json()

        counts = {"import": 1, "boe": 1, "allotment": 1}
        for tab in counts:
            page = get(tab)
            assert (page["offset"], page["limit"], page["total"], page["counts"]) == (0, 25, 1, counts)
            row, = page["rows"]
            if tab == "import":
                assert row["source_id"] == self.source.pk and row["version"] == 0
                assert "document_id" not in row
            else:
                document = self.boe if tab == "boe" else self.allotment
                line = self.boe_line if tab == "boe" else self.allotment_line
                assert (row["document_id"], row["id"], row["status"]) == (document.pk, line.pk, "NEEDS_MAPPING")
                assert "key" not in row
            assert get(tab, q="Exact cane sugar", hsn=self.hsn)["rows"] == [row]
            filtered = get(tab, hsn=self.hsn[:-1])
            assert filtered["rows"] == [] and filtered["total"] == 0 and filtered["counts"] == counts
            assert get(tab, q="missing description")["rows"] == []
            assert get(tab, q="missing description")["counts"] == counts
            assert get(tab, offset=1, limit=1)["rows"] == []

        self.approve()
        boe = get("boe")["rows"][0]
        self.confirm("boe", boe)
        for tab in counts:
            assert get(tab)["counts"] == {"import": 0, "boe": 0, "allotment": 1}
        assert get("boe")["rows"] == []
        assert get("allotment")["rows"][0]["approval_version"] == boe["approval_version"]

    def test_workspace_get_rejects_invalid_query_parameters(self):
        client = APIClient()
        self.user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
        client.force_authenticate(self.user)
        url = "/api/item-pivot/matching/item-name-mapping/import/approvals/"
        for field, value in (("tab", "unknown"), ("offset", -1), ("offset", 2**63),
                             ("limit", 0), ("limit", 201), ("limit", "bad"), ("q", "x" * 201)):
            response = client.get(url, {"view": "workspace", field: value})
            assert response.status_code == 400, response.content
            assert field in response.json()

    def test_api_preserves_permissions_and_checks_the_reviewed_source(self):
        url = "/api/item-pivot/matching/item-name-mapping/import/approvals/"
        client = APIClient()
        viewer = get_user_model().objects.create_user(username="operations-viewer")
        viewer.groups.add(Group.objects.get_or_create(name="LICENSE_VIEWER")[0])
        self.user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
        self.approve()
        client.force_authenticate(viewer)
        query = {"view": "workspace", "tab": "boe"}
        assert client.get(url, query).status_code == 403
        viewer.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
        page = client.get(url, query)
        assert page.status_code == 200, page.content
        data = page.json()
        assert data["counts"]["boe"] == data["counts"]["allotment"] == 1
        assert data["can_apply"] is False
        row = data["rows"][0]
        payload = {
            "kind": "boe", "row_id": row["id"],
            **{key: row[key] for key in ("approval_id", "approval_version", "document_id", "import_item_id", "source_revision")},
        }
        confirmation_url = url + "confirm-product/"
        assert client.post(confirmation_url, payload, format="json").status_code == 403
        client.force_authenticate(self.user)
        invalid = client.post(confirmation_url, {**payload, "source_revision": payload["source_revision"] + 1}, format="json")
        assert invalid.status_code == 409
        assert not ProductIdentificationConfirmation.objects.exists()
        confirmed = client.post(confirmation_url, payload, format="json")
        assert confirmed.status_code == 200, confirmed.content
        assert confirmed.json()["counts"]["boe"] == 0
        assert confirmed.json()["counts"]["allotment"] == 1
        retry = client.post(confirmation_url, payload, format="json")
        assert retry.json()["action"] == "UNCHANGED"
        assert ProductIdentificationConfirmation.objects.count() == 1

    def test_pending_projection_batches_records(self):
        self.approve()
        documents = BillOfEntryModel.objects.bulk_create(
            [BillOfEntryModel(bill_of_entry_number=f"BOE-TEST-{index}") for index in range(99)]
        )
        RowDetails.objects.bulk_create([RowDetails(bill_of_entry=doc, sr_number=self.source) for doc in documents])
        with CaptureQueriesContext(connection) as first:
            assert operations.pending_rows("boe", limit=1)["total"] == 100
        with CaptureQueriesContext(connection) as batch:
            result = operations.pending_rows("boe", limit=100)
        assert len(result["rows"]) == 100
        assert {row["status"] for row in result["rows"]} == {"PENDING"}
        assert len(batch) == len(first) <= 12
