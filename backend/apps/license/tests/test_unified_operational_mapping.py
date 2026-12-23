from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import DatabaseError, close_old_connections, connection, connections
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.models import ItemNameModel
from apps.license.models import LicenseImportItemsModel, ProductIdentificationConfirmation
from apps.license.tests.test_item_pivot_intelligence import IntelligenceFixture
from apps.reconciliation.models import BOEAllotmentAllocation

QUEUE = "/api/item-pivot/matching/item-name-mapping/import/approvals/"
CONFIRM = QUEUE + "confirm-product/"
HSN = "17019990"
LABEL = "SODA ASH"
KINDS = ("boe", "allotment")


class UnifiedOperationalMappingTests(IntelligenceFixture):
    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user(username="unified-mapping")
        self.user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.sequence = 0

    def source(self, description=LABEL, hsn=HSN, names=()):
        self.sequence += 1
        return self.item(self.licences[self.sequence % 2], self.sequence, hsn, description, "100", names=names)

    def operational_row(self, kind, source, target=None, name=None):
        self.sequence += 1
        amounts = dict(qty=Decimal("3"), cif_inr=Decimal("100.25"), cif_fc=Decimal("8.50"))
        name = name if name is not None else source.description
        if kind == "boe":
            document = BillOfEntryModel.objects.create(
                bill_of_entry_number=f"UNIFIED-BOE-{self.sequence}", product_name=name, planning_target_item=target,
            )
            if source is not None:
                RowDetails.objects.create(bill_of_entry=document, sr_number=source, **amounts)
            return document
        document = AllotmentModel.objects.create(
            company=self.company, item_name=name, invoice=f"UNIFIED-ALL-{self.sequence}",
            planning_target_item=target,
        )
        if source is not None:
            AllotmentItems.objects.create(allotment=document, item=source, **amounts)
        return document

    def page(self, **params):
        response = self.client.get(QUEUE, {"view": "workspace", "tab": "operational", **params})
        assert response.status_code == 200, response.content
        return response.json()

    def selected_row(self, kind, row):
        return next(value for value in self.page()["rows"] if (value["kind"], value["id"]) == (kind, row.pk))

    def request_for(self, row, target=None, **changes):
        return {
            "bulk": True,
            **{field: row[field] for field in (
                "kind", "document_id", "identity",
            )},
            "row_id": row["id"],
            "planning_item_id": (target or self.sugar).pk,
            "expected_planning_item_id": row["planning_item"]["id"] if row["planning_item"] else None,
            **changes,
        }

    def confirm(self, request):
        response = self.client.post(CONFIRM, request, format="json")
        assert response.status_code == 200, response.content
        return response.json()

    def test_group_sizes_across_both_sources(self):
        for boe, allotment in ((1, 0), (0, 1), (1, 1), (3, 0), (0, 3), (1, 3), (3, 1), (2, 2)):
            with self.subTest(boe=boe, allotment=allotment):
                description = f"Exact product {boe}-{allotment}"
                rows = {
                    kind: [self.operational_row(kind, self.source(description)) for _ in range(count)]
                    for kind, count in zip(KINDS, (boe, allotment), strict=True)
                }
                kind = "boe" if boe else "allotment"
                anchor = self.selected_row(kind, rows[kind][0])
                request = self.request_for(anchor)
                preview = self.client.get(CONFIRM, {
                    "kind": kind, "row_id": anchor["id"], "planning_item_id": self.sugar.pk,
                })
                assert preview.status_code == 200, preview.content
                assert preview.json()["eligible"] == {"boe": boe, "allotment": allotment}

                result = self.confirm(request)
                expected_ids = {kind: {row.pk for row in lines} for kind, lines in rows.items()}
                assert {kind: set(result["affected_ids"][kind]) for kind in KINDS} == expected_ids
                assert result["updated"] == result["removed_pending"] == {"boe": boe, "allotment": allotment}
                assert self.page(q=description)["rows"] == []
                confirmed = self.page(q=description, state="confirmed")
                assert confirmed["total"] == boe + allotment
                assert {row["planning_item"]["id"] for row in confirmed["rows"]} == {self.sugar.pk}

                history_count = ProductIdentificationConfirmation.objects.count()
                retry = self.confirm(request)
                assert retry["updated"] == {"boe": 0, "allotment": 0}
                assert retry["already_confirmed"] == {"boe": boe, "allotment": allotment}
                assert ProductIdentificationConfirmation.objects.count() == history_count

    def test_native_names_group_across_sources_independently_of_linked_names_and_hsn(self):
        anchor = self.operational_row("boe", self.source("Licence wording", names=[self.sugar]), name="Native product")
        match = self.operational_row(
            "allotment", self.source("Other licence wording", "17019991", [self.milk]), name="Native product",
        )
        unrelated = self.operational_row("boe", self.source("Native product", names=[self.sugar]), name="Different product")
        near = self.operational_row("allotment", self.source("Any wording"), name="native product")
        visible = self.page(q="Native product")["rows"]
        assert {(row["kind"], row["id"]) for row in visible} == {
            ("boe", anchor.pk), ("allotment", match.pk), ("allotment", near.pk),
        }
        row = self.selected_row("boe", anchor)
        assert row["product_name"] == "Native product"
        assert row["identity"] == {"item_id": None, "description": "Native product", "hsn": ""}
        result = self.confirm(self.request_for(row))
        assert result["affected_ids"] == {"boe": [anchor.pk], "allotment": [match.pk]}
        assert {(row["kind"], row["id"]) for row in self.page()["rows"]} == {
            ("boe", unrelated.pk), ("allotment", near.pk),
        }

    def test_product_name_can_be_used_without_an_import_item(self):
        anchor = self.operational_row("boe", self.source(), name="Unlinked product")
        unlinked = self.operational_row("allotment", None, name="Unlinked product")
        selected = self.selected_row("allotment", unlinked)
        assert not unlinked.allotment_details.exists()
        result = self.confirm(self.request_for(selected))
        assert result["affected_ids"] == {"boe": [anchor.pk], "allotment": [unlinked.pk]}
        assert set(ProductIdentificationConfirmation.objects.values_list("import_item_id", "source_revision")) == {(0, 0)}
        LicenseImportItemsModel.objects.filter(item_details__bill_of_entry=anchor).update(mapping_source_revision=1)
        assert self.page(state="confirmed")["total"] == 2

    def test_conflicting_target_is_protected_until_explicit_single_row_correction(self):
        anchor = self.operational_row("boe", self.source())
        protected = self.operational_row("allotment", self.source(), target=self.milk)
        peer = self.operational_row("allotment", self.source(), target=self.milk)
        result = self.confirm(self.request_for(self.selected_row("boe", anchor)))
        assert result["affected_ids"] == {"boe": [anchor.pk], "allotment": []}
        assert {(row["id"], row["planning_item"]["id"]) for row in result["conflicts"]} == {
            (protected.pk, self.milk.pk), (peer.pk, self.milk.pk),
        }
        protected_row = self.selected_row("allotment", protected)
        stale = self.request_for(protected_row, correction=True, expected_planning_item_id=None)
        assert self.client.post(CONFIRM, stale, format="json").status_code == 409
        corrected = self.confirm(self.request_for(protected_row, correction=True))
        assert corrected["affected_ids"] == {"boe": [], "allotment": [protected.pk]}
        assert self.selected_row("allotment", peer)["planning_item"]["id"] == self.milk.pk
        protected.refresh_from_db()
        assert protected.planning_target_item_id == self.milk.pk

    def test_stale_source_review_or_inactive_target_cannot_write_history(self):
        anchor = self.operational_row("boe", self.source())
        self.operational_row("allotment", self.source())
        request = self.request_for(self.selected_row("boe", anchor))
        self.sugar.is_active = False
        self.sugar.save(update_fields=["is_active"])
        rejected = self.client.post(CONFIRM, request, format="json")
        assert rejected.status_code == 400, rejected.content

        request["planning_item_id"] = self.milk.pk
        BillOfEntryModel.objects.filter(pk=anchor.pk).update(product_name="Changed native product")
        stale = self.client.post(CONFIRM, request, format="json")
        assert stale.status_code == 409, stale.content
        assert not ProductIdentificationConfirmation.objects.exists()

    def test_bulk_selection_activates_inactive_target_and_adds_licence_norm(self):
        from apps.core.models import HeadSIONNormsModel, SionNormClassModel
        from apps.license.models import LicenseExportItemModel

        source = self.source()
        norm = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="H999"), norm_class="E999")
        LicenseExportItemModel.objects.create(license=source.license, norm_class=norm)
        boe = self.operational_row("boe", source, name="RASIN")
        RowDetails.objects.get_or_create(bill_of_entry=boe, sr_number=source)
        self.sugar.is_active = False
        self.sugar.save(update_fields=["is_active"])
        self.confirm({"bulk": True, "planning_item_id": self.sugar.pk,
                      "documents": [{"kind": "boe", "document_id": boe.pk, "product_name": boe.product_name}]})
        self.sugar.refresh_from_db()
        boe.refresh_from_db()
        assert boe.planning_target_item_id == self.sugar.pk and boe.planning_mapping_status == "MAPPED_EXPLICIT"
        assert self.sugar.is_active
        assert self.sugar.norms.filter(pk=norm.pk).exists()

    def test_extra_item_becomes_group_member_with_its_link_rule_only_when_the_group_exists(self):
        from apps.core.models import HeadSIONNormsModel, ItemNameChildMembership, ItemNameNormMembership, SionNormClassModel
        from apps.license.models import LicenseExportItemModel

        source = self.source()
        norm = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="H998"), norm_class="E998")
        LicenseExportItemModel.objects.create(license=source.license, norm_class=norm)
        boe = self.operational_row("boe", source, name="RASIN")
        RowDetails.objects.get_or_create(bill_of_entry=boe, sr_number=source)
        request = {"bulk": True, "planning_item_id": self.sugar.pk, "also_item_ids": [self.milk.pk],
                   "member_conditions": {str(self.milk.pk): {"operator": "OR", "conditions": []}},
                   "documents": [{"kind": "boe", "document_id": boe.pk, "product_name": boe.product_name}]}
        assert self.confirm(request)["group_norms_updated"] == []  # no group for the item on this norm: skipped
        assert not ItemNameChildMembership.objects.filter(product=self.milk).exists()
        group = ItemNameNormMembership.objects.create(norm=norm, parent=self.sugar, is_active=True)
        boe2 = self.operational_row("boe", source, name="RASIN2")
        RowDetails.objects.get_or_create(bill_of_entry=boe2, sr_number=source)
        request["documents"] = [{"kind": "boe", "document_id": boe2.pk, "product_name": boe2.product_name}]
        assert self.confirm(request)["group_norms_updated"] == [norm.pk]
        member = ItemNameChildMembership.objects.get(norm_parent=group, product=self.milk)
        assert member.is_active and member.match_expression == {"operator": "OR", "conditions": []}

    def test_member_link_rule_autosave_updates_only_a_saved_member(self):
        from apps.core.models import HeadSIONNormsModel, ItemNameChildMembership, ItemNameNormMembership, SionNormClassModel

        norm = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="H997"), norm_class="E997")
        group = ItemNameNormMembership.objects.create(norm=norm, parent=self.sugar, is_active=True)
        url = "/api/sion-planning-rules/member-link-rule/"
        body = {"sion": norm.pk, "parent": self.sugar.pk, "product": self.milk.pk,
                "expression": {"operator": "OR", "conditions": [{"field": "HSN", "comparator": "STARTS_WITH", "value": "0405"}]}}
        assert self.client.post(url, body, format="json").status_code == 404  # not a saved member yet
        member = ItemNameChildMembership.objects.create(norm_parent=group, product=self.milk, is_active=True)
        assert self.client.post(url, body, format="json").status_code == 200
        member.refresh_from_db()
        assert member.match_expression["conditions"][0]["value"] == "0405"
        bad = self.client.post(url, {**body, "expression": {"operator": "OR", "conditions": [{"field": "NOPE", "value": "x"}]}}, format="json")
        assert bad.status_code == 400
        assert self.client.post(url, {**body, "expression": None}, format="json").status_code == 200
        member.refresh_from_db()
        assert member.match_expression is None

    def test_bulk_selection_reports_conflicts_and_replaces_only_when_asked(self):
        source = self.source()
        boe = self.operational_row("boe", source, name="RASIN")
        RowDetails.objects.get_or_create(bill_of_entry=boe, sr_number=source)
        ProductIdentificationConfirmation.objects.create(kind="boe", row_id=0, document_id=boe.pk, import_item_id=0, source_revision=0,
                                                        planning_item=self.milk, approval_version=0)
        request = {"bulk": True, "planning_item_id": self.sugar.pk,
                   "documents": [{"kind": "boe", "document_id": boe.pk, "product_name": boe.product_name}]}
        kept = self.confirm(request)
        assert kept["affected_ids"]["boe"] == [] and [c["id"] for c in kept["conflicts"]] == [boe.pk]
        replaced = self.confirm({**request, "replace_existing": True})
        assert replaced["affected_ids"]["boe"] == [boe.pk] and replaced["conflicts"] == []
        boe.refresh_from_db()
        assert boe.planning_target_item_id == self.sugar.pk  # the header had no target
        # An explicit bulk replace also retargets a header that already has another target.
        BillOfEntryModel.objects.filter(pk=boe.pk).update(planning_target_item=self.milk)
        self.confirm({**request, "replace_existing": True})
        boe.refresh_from_db()
        assert boe.planning_target_item_id == self.sugar.pk

    def test_bulk_selection_links_additional_item_names_to_the_licence_line(self):
        source = self.source()
        boe = self.operational_row("boe", source, name="RASIN")
        RowDetails.objects.get_or_create(bill_of_entry=boe, sr_number=source)
        self.confirm({"bulk": True, "planning_item_id": self.sugar.pk, "also_item_ids": [self.milk.pk, self.sugar.pk],
                      "documents": [{"kind": "boe", "document_id": boe.pk, "product_name": boe.product_name}]})
        boe.refresh_from_db()
        assert boe.planning_target_item_id == self.sugar.pk
        assert source.items.filter(pk=self.milk.pk).exists()

    def test_one_planning_decision_per_document_even_with_multiple_licence_lines(self):
        boe = self.operational_row("boe", self.source("Licence wording"), name="RASIN")
        allotment = self.operational_row("allotment", self.source("Different licence wording"), name="RASIN")
        RowDetails.objects.create(bill_of_entry=boe, sr_number=self.source("Another licence item"))
        allocation = AllotmentItems.objects.create(
            allotment=allotment, item=self.source("Another allocation"), planning_target_item=self.milk,
        )
        raisins = ItemNameModel.objects.create(name="RASIN", is_active=True)
        existing_line = boe.item_details.first()
        old = ProductIdentificationConfirmation.objects.create(
            kind="boe", row_id=existing_line.pk, document_id=boe.pk, import_item_id=existing_line.sr_number_id,
            source_revision=0, planning_item=self.milk, approval_version=0, confirmed_by=self.user,
        )
        before = self.financial_snapshot()
        assert self.page(q="RASIN")["total"] == 2
        selected = self.selected_row("boe", boe)
        assert selected["planning_item"] is None
        result = self.confirm(self.request_for(selected, target=raisins))
        assert result["affected_ids"] == {"boe": [boe.pk], "allotment": [allotment.pk]}
        assert self.page(state="confirmed")["total"] == 2
        assert set(ProductIdentificationConfirmation.objects.filter(row_id=0).values_list("planning_item_id", flat=True)) == {raisins.pk}
        assert ProductIdentificationConfirmation.objects.filter(pk=old.pk, planning_item=self.milk).exists()
        allocation.refresh_from_db()
        assert allocation.planning_target_item_id == self.milk.pk
        assert self.financial_snapshot() == before

    def test_existing_document_targets_are_protected(self):
        anchor = self.operational_row("boe", self.source())
        protected_boe = self.operational_row("boe", self.source(), target=self.milk)
        protected_allotment = self.operational_row("allotment", self.source(), target=self.milk)
        result = self.confirm(self.request_for(self.selected_row("boe", anchor)))
        assert result["affected_ids"] == {"boe": [anchor.pk], "allotment": []}
        assert {(row["kind"], row["id"], row["planning_item"]["id"]) for row in result["conflicts"]} == {
            ("boe", protected_boe.pk, self.milk.pk), ("allotment", protected_allotment.pk, self.milk.pk),
        }

    def test_boe_confirmation_updates_direct_and_active_linked_allotments(self):
        boe = self.operational_row("boe", self.source(), name="RASIN")
        direct = self.operational_row("allotment", None, name="Direct shipment allotment")
        allocated = self.operational_row("allotment", self.source(), name="Allocated shipment")
        reversed_allotment = self.operational_row("allotment", self.source(), name="Reversed shipment")
        conflict = self.operational_row("allotment", None, target=self.milk, name="Previously planned shipment")
        boe.allotment.add(direct, conflict)
        debit = boe.item_details.get()
        active_link = BOEAllotmentAllocation.objects.create(row_details=debit, allotment_item=allocated.allotment_details.get())
        BOEAllotmentAllocation.objects.create(
            row_details=debit, allotment_item=reversed_allotment.allotment_details.get(),
            status=BOEAllotmentAllocation.STATUS_REVERSED, is_current=False,
        )
        before = self.financial_snapshot()
        request = self.request_for(self.selected_row("boe", boe))
        result = self.confirm(request)
        assert set(result["affected_ids"]["allotment"]) == {direct.pk, allocated.pk}
        assert result["affected_ids"]["boe"] == [boe.pk]
        assert [entry["id"] for entry in result["conflicts"]] == [conflict.pk]
        assert {row["id"] for row in self.page()["rows"]} == {reversed_allotment.pk, conflict.pk}
        assert self.confirm(request)["updated"] == {"boe": 0, "allotment": 0}
        active_link.refresh_from_db()
        assert active_link.is_current and active_link.status == BOEAllotmentAllocation.STATUS_ACTIVE
        assert self.financial_snapshot() == before

    def test_bulk_document_selection_previews_and_removes_only_selected_and_linked_documents(self):
        boe = self.operational_row("boe", self.source(), name="RASIN")
        same_name = self.operational_row("boe", self.source(), name="RASIN")
        selected = self.operational_row("allotment", None, name="Another product")
        linked = self.operational_row("allotment", None, name="Shipment reservation")
        boe.allotment.add(linked)
        request = {
            "bulk": True, "planning_item_id": self.sugar.pk,
            "documents": [
                {"kind": "boe", "document_id": boe.pk, "product_name": boe.product_name},
                {"kind": "allotment", "document_id": selected.pk, "product_name": selected.item_name},
            ],
        }
        preview = self.confirm({**request, "preview": True})
        assert preview["eligible"] == {"boe": 1, "allotment": 2}
        assert not ProductIdentificationConfirmation.objects.exists()
        stale = {**request, "documents": [dict(request["documents"][0], product_name="Earlier name")]}
        assert self.client.post(CONFIRM, stale, format="json").status_code == 409
        result = self.confirm(request)
        assert result["affected_ids"] == {"boe": [boe.pk], "allotment": sorted([selected.pk, linked.pk])}
        assert result["removed_pending"] == {"boe": 1, "allotment": 2}
        assert [(row["kind"], row["id"]) for row in self.page()["rows"]] == [("boe", same_name.pk)]
        assert self.confirm(request)["updated"] == {"boe": 0, "allotment": 0}
        assert ProductIdentificationConfirmation.objects.filter(row_id=0).count() == 3

    def test_blank_document_name_cannot_use_the_licence_as_a_fallback(self):
        anchor = self.operational_row("boe", self.source(), name="")
        row = self.selected_row("boe", anchor)
        assert row["status"] == "NEEDS_MAPPING"
        assert row["product_name"] == "" and row["identity"] is None
        review = self.client.get(CONFIRM, {"kind": "boe", "row_id": anchor.pk, "planning_item_id": self.sugar.pk})
        assert review.status_code == 409, review.content
        assert not ProductIdentificationConfirmation.objects.exists()

    def financial_snapshot(self):
        records = {
            RowDetails: ("qty", "cif_inr", "cif_fc", "bill_of_entry_id", "sr_number_id"),
            AllotmentItems: ("qty", "cif_inr", "cif_fc", "allotment_id", "item_id", "planning_target_item_id"),
            LicenseImportItemsModel: (
                "description", "hs_code_id", "quantity", "available_quantity", "cif_fc", "cif_inr",
                "available_value", "debited_quantity", "debited_value", "allotted_quantity", "allotted_value",
            ),
        }
        return {model: list(model.objects.order_by("pk").values_list(*fields)) for model, fields in records.items()}

    def test_failed_transaction_rolls_back_both_sources_and_preserves_financial_data(self):
        anchor = self.operational_row("boe", self.source())
        self.operational_row("allotment", self.source())
        before = self.financial_snapshot()
        request = self.request_for(self.selected_row("boe", anchor))
        manager = ProductIdentificationConfirmation.objects
        bulk_create = manager.bulk_create

        def fail_after_insert(*args, **kwargs):
            bulk_create(*args, **kwargs)
            raise DatabaseError("Force a failure after history inserts")

        self.client.raise_request_exception = False
        with patch.object(manager, "bulk_create", side_effect=fail_after_insert):
            assert self.client.post(CONFIRM, request, format="json").status_code == 500
        self.client.raise_request_exception = True
        assert not ProductIdentificationConfirmation.objects.exists()
        assert self.page()["total"] == 2
        assert self.financial_snapshot() == before

        result = self.confirm(request)
        assert result["updated"] == {"boe": 1, "allotment": 1}
        assert self.financial_snapshot() == before

    def test_select_matching_uses_search_across_pages_and_selects_and_confirms_the_whole_queue(self):
        BillOfEntryModel.objects.bulk_create([
            BillOfEntryModel(bill_of_entry_number=f"Cap BOE {index}", product_name="Cap test")
            for index in range(700)
        ])
        AllotmentModel.objects.bulk_create([
            AllotmentModel(company=self.company, invoice=f"Cap AL {index}", item_name="Cap test")
            for index in range(351)
        ])
        unrelated = self.operational_row("boe", None, name="Unrelated")
        blank = self.operational_row("allotment", None, name="   ")
        response = self.client.get(QUEUE, {
            "view": "workspace", "tab": "operational", "q": "Cap test", "select_matching": True, "offset": 25, "limit": 25,
        })
        assert response.status_code == 200, response.content
        documents = response.json()["documents"]
        assert len(documents) == 1051  # no 1000 cap: every matching pending document
        keys = {(row["kind"], row["document_id"]) for row in documents}
        assert len(keys) == 1051
        assert {kind for kind, _ in keys} == set(KINDS)
        assert ("boe", unrelated.pk) not in keys and ("allotment", blank.pk) not in keys
        assert self.client.post(CONFIRM, {
            "bulk": True, "documents": [*documents, documents[0]], "planning_item_id": self.sugar.pk,
        }, format="json").status_code == 400
        result = self.confirm({"bulk": True, "documents": documents, "planning_item_id": self.sugar.pk})
        assert sum(result["updated"].values()) == 1051
        assert self.page(q="Cap test")["total"] == 0
        unfiltered = self.client.get(QUEUE, {
            "view": "workspace", "tab": "operational", "select_matching": True,
        }).json()["documents"]
        assert len(unfiltered) == 1
        assert ("allotment", blank.pk) not in {(row["kind"], row["document_id"]) for row in unfiltered}

    def test_queue_paginates_both_sources_without_per_row_queries(self):
        for kind in KINDS:
            for _ in range(5):
                self.operational_row(kind, self.source())
        with CaptureQueriesContext(connection) as first:
            narrow = self.page(q=LABEL, offset=0, limit=1)
        with CaptureQueriesContext(connection) as batch:
            wide = self.page(q=LABEL, offset=1, limit=9)
        assert len(batch) <= len(first) + 2
        assert len(narrow["rows"]) == 1 and len(wide["rows"]) == 9
        assert narrow["total"] == wide["total"] == 10
        combined = {(row["kind"], row["id"]) for row in narrow["rows"] + wide["rows"]}
        assert len(combined) == 10
        assert {kind for kind, _ in combined} == set(KINDS)
        assert self.page(q="different product")["rows"] == []


class ConcurrentOperationalMappingTests(TransactionTestCase):
    item = IntelligenceFixture.item
    source = UnifiedOperationalMappingTests.source
    operational_row = UnifiedOperationalMappingTests.operational_row
    page = UnifiedOperationalMappingTests.page
    selected_row = UnifiedOperationalMappingTests.selected_row
    request_for = UnifiedOperationalMappingTests.request_for

    def test_simultaneous_identical_requests_write_once_per_document(self):
        IntelligenceFixture.setUp(self)
        self.sequence = 0
        user = get_user_model().objects.create_user(username="concurrent-mapping")
        user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
        self.client = APIClient()
        self.client.force_authenticate(user)
        # Fixture writes have their own signals, but this test concerns the
        # concurrent workspace transaction and must not enqueue real jobs.
        with patch("apps.license.services.replan_requests._publish_after_commit"):
            anchor = self.operational_row("boe", self.source())
            second = self.operational_row("allotment", self.source())
        payload = self.request_for(self.selected_row("boe", anchor))
        barrier = Barrier(2)

        def submit():
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(get_user_model().objects.get(pk=user.pk))
                barrier.wait(timeout=10)
                response = client.post(CONFIRM, payload, format="json")
                assert response.status_code == 200, response.content
                return response.json()["updated"]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [workers.submit(submit) for _ in range(2)]
            counts = [result.result(timeout=20) for result in results]
        assert sorted(pair["boe"] + pair["allotment"] for pair in counts) == [0, 2]
        history = list(ProductIdentificationConfirmation.objects.values_list("kind", "document_id", "planning_item_id"))
        assert sorted(history) == [
            ("allotment", second.pk, self.sugar.pk), ("boe", anchor.pk, self.sugar.pk),
        ]
