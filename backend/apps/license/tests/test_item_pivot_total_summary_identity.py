"""E1 Total Summary ↔ licence detail (owner report 2026-11-20: Total Summary inconsistent with the notification detail).

Root causes pinned here:
1. Each notification's Item Summary was built from the matrix (product-category columns, several Item Names merged), the
   Total Summary from the canonical projection — two row identities. Both now read the one projection.
2. The projection keyed by the merged cell's single ``canonical_item_id``: every source in a category cell was credited to
   the first Item Name, and every cell with no Item Name merged into one row named after whichever came first
   ("Packing Material :- PP film grade" holding nuts / starch HSNs). Cells carry separate identity parts, and the Item
   Pivot summary aggregates their amounts under the approved Item Name across SIONs.
"""
import io
import json
from datetime import date, timedelta
from decimal import Decimal

import openpyxl
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT, GE
from apps.core.models import (CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemNameModel, NotificationNumber, PurchaseStatus,
                              SionNormClassModel)
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan, ProductIdentificationConfirmation,
)
from apps.license.services.item_pivot_item_summary import NO_ITEM_NAME_CATEGORY, project_item_summary
from apps.license.services.item_pivot_mapping_identity import ReportingIdentities, SourceNames
from apps.license.services.item_pivot_service import UNATTRIBUTED_CATEGORY
from apps.license.services.product_intelligence import import_item_approval
from apps.license.api.views.item_pivot_report import ItemPivotReportView

METRICS = (("total_qty", "adjusted_total_qty"), ("allotted_qty", "allotted_qty"), ("allotted_cif", "allotted_cif"),
           ("boe_used_qty", "debited_qty"), ("boe_used_cif", "boe_used_cif"), ("planned_qty", "effective_planned_qty"),
           ("planned_cif", "effective_planned_cif"))


class TotalSummaryIdentityTests(TestCase):
    def setUp(self):
        self.company = CompanyModel.objects.create(iec="E1TOTAL", name="E1 Total Summary Exporter")
        self.status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
        head = HeadSIONNormsModel.objects.create(name="E1 total summary")
        self.sion, _ = SionNormClassModel.objects.get_or_create(norm_class="E1", defaults={"head_norm": head, "is_active": True})
        self.hsn, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
        self.nut_hsn, _ = HSCodeModel.objects.get_or_create(hs_code="08029900")
        other_norm, _ = SionNormClassModel.objects.get_or_create(norm_class="A3627", defaults={"head_norm": head, "is_active": True})
        # PP is valid for E1 through the authoritative multi-norm link only (legacy FK another norm); FOIL through the FK.
        self.pp, _ = ItemNameModel.objects.get_or_create(name="PP TOTALTEST", defaults={"sion_norm_class": other_norm})
        self.pp.norms.add(self.sion)
        self.foil, _ = ItemNameModel.objects.get_or_create(name="ALUMINIUM FOIL TOTALTEST", defaults={"sion_norm_class": self.sion})
        self.e5_only, _ = ItemNameModel.objects.get_or_create(name="E5 ONLY TOTALTEST", defaults={"sion_norm_class": other_norm})
        self.l1 = self.licence("E1TOT-001", "N1/TEST")
        self.l2 = self.licence("E1TOT-002", "N2/TEST")
        self.mitc, _ = PurchaseStatus.objects.get_or_create(code="MI", defaults={"label": "MITC"})
        self.l3 = self.licence("E1TOT-003", "N2/TEST", status=self.mitc)  # same notification, other company
        # l1: PP planned; FOIL unplanned with the same HSN and the same packing description (same matrix category column)
        self.pp_src = self.item(self.l1, 1, "Packing Material - PP", "1000", "5000", names=[self.pp])
        self.foil_src = self.item(self.l1, 2, "Packing Material - PP", "400", "2000", names=[self.foil])
        LicenseItemPlan.objects.create(license=self.l1, import_item=self.pp_src, item_name=self.pp, planned_quantity=Decimal("100"),
                                       planned_cif_fc=Decimal("500"), allocation_provenance={"strategy": "STANDARD", "source_item_ids": [self.pp_src.pk], "sion": "E1"})
        # l1: a source with no Item Name and a source with two Item Names — neither is guessed onto an item
        self.unmapped = self.item(self.l1, 3, "Packing Material :- PP film grade", "70", "300", names=[], hsn=self.nut_hsn)
        self.ambiguous = self.item(self.l1, 4, "Packing Material - PP / Foil", "30", "100", names=[self.pp, self.foil])
        self.wrong_norm = self.item(self.l1, 5, "Packing film", "20", "60", names=[self.e5_only])
        # l2 (other notification): PP unplanned, with a BOE
        self.pp_src2 = self.item(self.l2, 1, "PP granules", "500", "2500", names=[self.pp])
        boe = BillOfEntryModel.objects.create(company=self.company, bill_of_entry_number="E1TOT-BOE", bill_of_entry_date=date.today(),
                                              exchange_rate=Decimal("80"), product_name="PP")
        RowDetails.objects.create(bill_of_entry=boe, sr_number=self.pp_src2, transaction_type=DEBIT, qty=Decimal("50"), cif_fc=Decimal("250"),
                                  cif_inr=Decimal("20000"))
        self.pp_src3 = self.item(self.l3, 1, "PP granules", "200", "900", names=[self.pp])

    def licence(self, number, notification, status=None):
        code, _ = NotificationNumber.objects.get_or_create(code=notification, defaults={"label": notification})
        lic = LicenseDetailsModel.objects.create(license_number=number, license_date=date.today() - timedelta(days=1),
                                                 license_expiry_date=date.today() + timedelta(days=60), exporter=self.company,
                                                 purchase_status=status or self.status, notification_number=code)
        LicenseExportItemModel.objects.create(license=lic, norm_class=self.sion, cif_fc=Decimal("10000"))
        return lic

    def item(self, lic, serial, description, qty, cif, *, names, hsn=None):
        row = LicenseImportItemsModel.objects.create(license=lic, serial_number=serial, hs_code=hsn or self.hsn, description=description,
                                                     quantity=Decimal(qty), available_quantity=Decimal(qty), cif_fc=Decimal(cif))
        row.items.set(names)
        return row

    def report(self, sion_norm: str | None = "E1", **filters):
        data = ItemPivotReportView().generate_report(min_balance=-10 ** 9, license_status="all", sion_norm=sion_norm, **filters)
        ours = {self.l1.pk, self.l2.pk, self.l3.pk}
        groups = [g for g in data["notification_groups"] if {r["license_id"] for r in g["licenses"]} & ours]
        return data, groups

    def rows(self, projection):
        return {(r["canonical_item_id"], r["item_name"]): r for r in projection["item_summary"]}

    def test_total_summary_is_the_aggregation_of_every_licence_detail_cell_and_of_the_notification_summaries(self):
        data, groups = self.report()
        assert len(groups) == 3  # N1 · GLOBAL EXIM, N2 · GLOBAL EXIM, N2 · MITC
        grand = data["grand_total"]
        cells = [c for g in data["notification_groups"] for r in g["licenses"] for c in r["items"].values()]
        for summary_field, cell_field in METRICS:
            detail = sum((max(Decimal(str(c.get(cell_field) or 0)), 0) for c in cells), Decimal("0"))
            total = sum((Decimal(r[summary_field]) for r in grand["item_summary"]), Decimal("0"))
            notifications = sum((Decimal(r[summary_field]) for g in data["notification_groups"] for r in g["item_summary"]), Decimal("0"))
            assert total == detail == notifications, (summary_field, total, detail, notifications)
        check = grand["summary_check"]
        assert check["consistent"] and check["notifications_reconciled"]
        assert all(g["reconciliation"]["reconciled"] for g in groups)  # per licence

    def test_licence_count_is_distinct_and_states_its_notification_population(self):
        data, groups = self.report()
        check = data["grand_total"]["summary_check"]
        assert check["distinct_license_count"] == data["grand_total"]["license_count"] == sum(p["license_count"] for p in check["license_population"])
        pp = self.rows(data["grand_total"])[(self.pp.pk, "PP TOTALTEST")]
        assert pp["license_count"] == 3  # distinct licences (l1 plan, l2 and l3 unplanned), not cells

    def test_sources_without_a_single_item_name_are_not_attributed_with_their_source_rows(self):
        _data, groups = self.report()
        g1 = next(g for g in groups if any(r["license_id"] == self.l1.pk for r in g["licenses"]))
        rows = self.rows(g1)
        na = rows[(None, NO_ITEM_NAME_CATEGORY)]
        assert Decimal(na["total_qty"]) == Decimal("120")  # 70 unmapped + 30 ambiguous + 20 other-norm name, never PP / FOIL
        reasons = {(rec["import_item_id"], rec["reason"]) for rec in na["source_records"]}
        assert reasons == {(self.unmapped.pk, "no_item_name"), (self.ambiguous.pk, "ambiguous_item_name"),
                           (self.wrong_norm.pk, "item_name_not_valid_for_norm")}
        rec = next(rec for rec in na["source_records"] if rec["import_item_id"] == self.unmapped.pk)
        assert (rec["license_number"], rec["serial_number"], rec["hsn_code"]) == ("E1TOT-001", 3, "08029900")  # provenance kept
        assert "08029900" not in rows[(self.pp.pk, "PP TOTALTEST")]["hsn_codes"]  # nut HSN never on PP

    def test_different_item_names_sharing_hsn_and_category_stay_separate_rows(self):
        _data, groups = self.report()
        g1 = next(g for g in groups if any(r["license_id"] == self.l1.pk for r in g["licenses"]))
        rows = self.rows(g1)
        assert Decimal(rows[(self.pp.pk, "PP TOTALTEST")]["total_qty"]) == Decimal("1000")
        assert Decimal(rows[(self.foil.pk, "ALUMINIUM FOIL TOTALTEST")]["total_qty"]) == Decimal("400")
        assert rows[(self.foil.pk, "ALUMINIUM FOIL TOTALTEST")]["hsn_codes"] == ["39021000"]

    def test_shared_item_report_projection_retains_separate_norm_rows(self):
        def cell(sion, qty):
            return {"canonical_item_id": 7, "item_name": "SUGAR", "sion": sion, "total_qty": qty, "adjusted_total_qty": qty,
                    "debited_qty": "0", "allotted_qty": "0", "boe_used_cif": "0", "allotted_cif": "0"}
        projection = project_item_summary([{"license_id": 1, "items": {"SUGAR:E1": cell("E1", "10"), "SUGAR:E5": cell("E5", "4")}}])
        assert sorted((r["sion"], r["total_qty"]) for r in projection["item_summary"]) == [("E1", "10.000"), ("E5", "4.000")]



    def test_reporting_projection_keeps_unresolved_identity_with_usage_visible_as_exception(self):
        reporting_identities = ReportingIdentities(
            names={self.pp.pk: self.pp.name},
            sources={self.pp_src.pk: SourceNames(frozenset(), False, "ambiguous_item_name")},
        )
        projection = project_item_summary([
            {"license_id": self.l1.pk, "license_number": self.l1.license_number, "items": {
                "PP:E1": {
                    "canonical_item_id": self.pp.pk, "item_name": self.pp.name, "sion": "E1",
                    "total_qty": "0", "adjusted_total_qty": "0", "debited_qty": "2",
                    "allotted_qty": "0", "billed_qty": "0", "boe_used_cif": "20.00",
                    "allotted_cif": "0", "billed_cif": "0", "hsn_codes": ["00123456"],
                    "identity_sources": [{
                        "import_item_id": self.pp_src.pk, "serial_number": self.pp_src.serial_number,
                        "hsn_code": "00123456", "description": self.pp_src.description, "unit": "KG",
                    }],
                },
            }}
        ], reporting_identities=reporting_identities)

        rows = projection["item_summary"]
        exception = next(row for row in rows if row["canonical_item_id"] is None)

        assert exception["item_name"] == NO_ITEM_NAME_CATEGORY
        assert exception["identity_key"] == "no_item_name:E1"
        assert exception["source_records"][0]["reason"] == "ambiguous_item_name"
        assert exception["source_records"][0]["hsn_code"] == "00123456"
        assert Decimal(exception["boe_used_cif"]) == Decimal("20.00")
        assert not [row for row in rows if row["canonical_item_id"] == self.pp.pk]

    def test_reporting_projection_keeps_same_master_id_separate_per_normalized_sion(self):
        reporting_identities = ReportingIdentities(
            names={self.pp.pk: self.pp.name},
            sources={self.pp_src.pk: SourceNames(frozenset({self.pp.pk}), True)},
        )

        def cell(sion, qty):
            return {
                "canonical_item_id": self.pp.pk, "item_name": self.pp.name, "sion": sion,
                "total_qty": qty, "adjusted_total_qty": qty, "debited_qty": "0",
                "allotted_qty": "0", "billed_qty": "0", "boe_used_cif": "0",
                "allotted_cif": "0", "billed_cif": "0", "hsn_codes": ["00123456"],
                "identity_sources": [{"import_item_id": self.pp_src.pk, "hsn_code": "00123456", "unit": "KG"}],
            }

        projection = project_item_summary([
            {"license_id": self.l1.pk, "license_number": self.l1.license_number, "items": {
                "PP:E1": cell(" E1 ", "10"),
                "PP:E5": cell("E5", "4"),
            }}
        ], reporting_identities=reporting_identities)

        rows = sorted(
            (row["canonical_item_id"], row["sion"], row["identity_key"], row["hsn_codes"], Decimal(row["total_qty"]))
            for row in projection["item_summary"]
            if row["canonical_item_id"] == self.pp.pk
        )
        assert rows == [
            (self.pp.pk, "E1", f"{self.pp.pk}:E1", ["00123456"], Decimal("10.000")),
            (self.pp.pk, "E5", f"{self.pp.pk}:E5", ["00123456"], Decimal("4.000")),
        ]

    def test_item_pivot_uses_one_master_id_across_sions_licences_and_hsns(self):
        other_norm = self.pp.sion_norm_class
        LicenseExportItemModel.objects.filter(license=self.l3).update(norm_class=other_norm)
        additional_hsn, _ = HSCodeModel.objects.get_or_create(hs_code="39023000")
        LicenseImportItemsModel.objects.filter(pk=self.pp_src3.pk).update(hs_code=additional_hsn)
        data, _groups = self.report(sion_norm=None)
        matches = sorted(
            [row for row in data["grand_total"]["item_summary"] if row["canonical_item_id"] == self.pp.pk],
            key=lambda row: row["sion"],
        )
        assert len(matches) == 2
        by_sion = {row["sion"]: row for row in matches}

        e1 = by_sion[self.sion.norm_class]
        assert e1["item_name"] == self.pp.name
        assert e1["identity_key"] == f"{self.pp.pk}:{self.sion.norm_class}"
        assert e1["hsn_codes"] == [self.hsn.hs_code]
        assert e1["license_count"] == 2
        assert Decimal(e1["total_qty"]) == Decimal("1500")
        assert Decimal(e1["planned_cif"]) == Decimal("500")
        assert Decimal(e1["boe_used_cif"]) == Decimal("250")

        other = by_sion[other_norm.norm_class]
        assert other["item_name"] == self.pp.name
        assert other["identity_key"] == f"{self.pp.pk}:{other_norm.norm_class}"
        assert other["hsn_codes"] == [additional_hsn.hs_code]
        assert other["license_count"] == 1
        assert Decimal(other["total_qty"]) == Decimal("200")
        assert Decimal(other["planned_cif"]) == Decimal("0")
        assert Decimal(other["boe_used_cif"]) == Decimal("0")
        assert data["grand_total"]["summary_check"]["consistent"]

    def test_approved_master_name_relabels_a_stale_plan_without_changing_financial_amounts(self):
        exact_name = ItemNameModel.objects.create(name="Polypropylene, food-grade (Canonical)", sion_norm_class=self.sion)
        description = "Legacy packing grade with an exact product approval"
        first = self.item(self.l1, 6, description, "120", "600", names=[self.pp])
        second = self.item(self.l2, 2, description, "50", "250", names=[self.pp])
        plan = LicenseItemPlan.objects.create(
            license=self.l1, import_item=first, item_name=self.pp,
            planned_quantity=Decimal("40"), planned_cif_fc=Decimal("200"), planning_rule_priority=7,
            allocation_provenance={"strategy": "STANDARD", "source_item_ids": [first.pk], "sion": "E1"},
        )
        before, _ = self.report()
        view = ItemPivotReportView()
        request = RequestFactory().get("/item-pivot/", {
            "license_numbers": f"{self.l1.license_number},{self.l2.license_number}", "license_status": "all",
            "min_balance": -10**9, "sion_norm": "E1",
        })
        cached = json.loads(view.get(request).content)
        assert (exact_name.pk, exact_name.name) not in self.rows(cached["grand_total"])
        approver = get_user_model().objects.create_user(username="pivot-canonical-approval")
        with self.captureOnCommitCallbacks(execute=True):
            approval = import_item_approval.approve(
                description=description, hsn=self.hsn.hs_code, item_id=exact_name.pk, user=approver,
            )
        refreshed = json.loads(view.get(request).content)
        assert (exact_name.pk, exact_name.name) in self.rows(refreshed["grand_total"])
        assert approval["applied"] == 2
        assert list(second.items.values_list("pk", flat=True)) == [exact_name.pk]

        after, _ = self.report()
        canonical = self.rows(after["grand_total"])[(exact_name.pk, exact_name.name)]
        assert canonical["license_count"] == 2
        assert Decimal(canonical["total_qty"]) == Decimal("170")
        assert Decimal(canonical["planned_qty"]) == Decimal("40")
        assert Decimal(canonical["planned_cif"]) == Decimal("200")
        assert Decimal(self.rows(after["grand_total"])[(self.pp.pk, self.pp.name)]["planned_cif"]) == Decimal("500")
        for field in ("total_qty", "planned_qty", "planned_cif", "boe_used_cif", "allotted_cif", "balance_qty", "balance_cif"):
            assert after["grand_total"]["item_summary_totals"][field] == before["grand_total"]["item_summary_totals"][field]
        assert after["global_summary"] == before["global_summary"]
        assert after["grand_total"]["summary_check"]["consistent"]
        plan.refresh_from_db()
        assert plan.item_name_id == self.pp.pk and plan.planned_cif_fc == Decimal("200")
        response = ItemPivotReportView().export_to_excel_streaming(min_balance=-10 ** 9, license_status="all", sion_norm="E1")
        workbook = openpyxl.load_workbook(io.BytesIO(b"".join(response.streaming_content)), data_only=True)
        exported_names = [row[0] for row in workbook["TOTAL_Summary"].values if row[0]]
        assert exact_name.name in exported_names
        assert f"7 · {exact_name.name}" not in exported_names
        assert any(str(name).casefold() == "unmapped items" for name in exported_names)

    def test_rutile_and_rutile_35_stay_separate_without_an_approved_alias(self):
        rutile_norm, _ = SionNormClassModel.objects.get_or_create(
            norm_class="A3627",
            defaults={"head_norm": self.sion.head_norm, "is_active": True},
        )
        rutile = ItemNameModel.objects.create(name="RUTILE TEST")
        rutile_35 = ItemNameModel.objects.create(name="RUTILE 3.5 TEST")
        rutile.norms.add(rutile_norm)
        rutile_35.norms.add(rutile_norm)
        lic = self.licence("RUTILE-SEP-001", "RUTILE")
        LicenseExportItemModel.objects.filter(license=lic).update(norm_class=rutile_norm)
        first = self.item(lic, 1, "RUTILE GRADE", "100", "1000", names=[rutile], hsn=self.hsn)
        second = self.item(lic, 2, "RUTILE 3.5 GRADE", "50", "500", names=[rutile_35], hsn=self.hsn)

        data, _groups = self.report(sion_norm="A3627", license_numbers=[lic.license_number])
        row = next(
            row for group in data["notification_groups"] for row in group["licenses"]
            if row["license_id"] == lic.pk
        )

        cells_by_identity = {
            tuple(part["canonical_item_id"] for part in cell.get("identity_parts", [])): cell
            for cell in row["items"].values()
        }
        assert (rutile.pk,) in cells_by_identity
        assert (rutile_35.pk,) in cells_by_identity
        assert cells_by_identity[(rutile.pk,)] is not cells_by_identity[(rutile_35.pk,)]
        assert Decimal(cells_by_identity[(rutile.pk,)]["total_qty"]) == first.quantity
        assert Decimal(cells_by_identity[(rutile_35.pk,)]["total_qty"]) == second.quantity

    def test_walnut_debit_follows_exact_import_item_not_shared_canonical_name(self):
        food = ItemNameModel.objects.create(name="WALNUT FOOD")
        fibre = ItemNameModel.objects.create(name="WALNUT FIBRE")
        food.norms.add(self.sion)
        fibre.norms.add(self.sion)
        lic = self.licence("WALNUT-001", "WALNUT")
        kernel = self.item(lic, 1, "WALNUT KERNEL 0802", "1000", "1000", names=[food], hsn=self.nut_hsn)
        shell = self.item(lic, 2, "WALNUT SHELL FIBRE DIETARY 0802", "1000", "1000", names=[fibre], hsn=self.nut_hsn)
        boe = BillOfEntryModel.objects.create(
            company=self.company,
            bill_of_entry_number="WALNUT-BOE",
            bill_of_entry_date=date.today(),
            exchange_rate=Decimal("80"),
            product_name="Walnut Kernel",
            planning_target_item=food,
            planning_mapping_status="MAPPED_EXPLICIT",
        )
        RowDetails.objects.create(
            bill_of_entry=boe,
            sr_number=kernel,
            transaction_type=DEBIT,
            qty=Decimal("1000"),
            cif_fc=Decimal("1000"),
            cif_inr=Decimal("80000"),
        )

        data, _groups = self.report(sion_norm="E1", license_numbers=[lic.license_number])
        rows = self.rows(data["grand_total"])

        assert Decimal(rows[(food.pk, food.name)]["boe_used_cif"]) == Decimal("1000.00")
        assert Decimal(rows[(fibre.pk, fibre.name)]["boe_used_cif"]) == Decimal("0.00")
        assert Decimal(rows[(food.pk, food.name)]["boe_used_qty"]) == Decimal("1000.000")
        assert Decimal(rows[(fibre.pk, fibre.name)]["boe_used_qty"]) == Decimal("0.000")
        assert shell.pk not in {
            source["import_item_id"]
            for source in rows[(food.pk, food.name)]["import_items"]
        }

    def test_category_like_description_and_plan_target_do_not_guess_a_missing_mapping(self):
        source = self.item(self.l1, 6, self.pp.name, "65", "325", names=[])
        LicenseItemPlan.objects.create(
            license=self.l1, import_item=source, item_name=self.pp,
            planned_quantity=Decimal("10"), planned_cif_fc=Decimal("50"),
            allocation_provenance={"strategy": "STANDARD", "source_item_ids": [source.pk], "sion": "E1"},
        )
        data, _groups = self.report()
        mapped = self.rows(data["grand_total"])[(self.pp.pk, self.pp.name)]
        assert Decimal(mapped["planned_cif"]) == Decimal("500")
        unmatched = next(row for row in data["grand_total"]["item_summary"] if (
            row["canonical_item_id"] is None and any(record["import_item_id"] == source.pk for record in row.get("source_records", []))
        ))
        assert Decimal(unmatched["planned_cif"]) == Decimal("50")
        assert data["grand_total"]["summary_check"]["consistent"]

    def test_c969_keeps_entitlement_categories_separate_from_the_canonical_summary(self):
        c969, _ = SionNormClassModel.objects.get_or_create(
            norm_class="C969", defaults={"head_norm": self.sion.head_norm, "is_active": True},
        )
        LicenseExportItemModel.objects.filter(license=self.l3).update(norm_class=c969)
        exact = ItemNameModel.objects.create(name="Polypropylene – C969 grade", sion_norm_class=c969)
        self.pp_src3.items.set([exact])
        data, groups = self.report(sion_norm="C969")
        assert len(groups) == 1
        for projection in (groups[0], data["grand_total"]):
            row = self.rows(projection)[(exact.pk, exact.name)]
            assert row["sions"] == ["C969"]
            assert Decimal(row["total_qty"]) == Decimal("200")
        assert data["c969_entitlement"]["rows"]
        assert groups[0]["c969_entitlement"]["rows"]

    def test_linked_import_item_groups_usage_while_engine_attribution_stays_intact(self):
        boe = BillOfEntryModel.objects.create(
            company=self.company, bill_of_entry_number="E1TOT-CANONICAL-DOC", bill_of_entry_date=date.today(),
            product_name="FOIL",
        )
        BillOfEntryModel.objects.filter(pk=boe.pk).update(planning_target_item=self.foil, planning_mapping_status="MAPPED_EXPLICIT")
        RowDetails.objects.create(
            bill_of_entry=boe, sr_number=self.pp_src, transaction_type=DEBIT,
            qty=Decimal("5"), cif_fc=Decimal("40"), cif_inr=Decimal("3200"),
        )
        allotment = AllotmentModel.objects.create(company=self.company, item_name="FOIL")
        AllotmentModel.objects.filter(pk=allotment.pk).update(planning_target_item=self.foil, planning_mapping_status="MAPPED_EXPLICIT")
        AllotmentItems.objects.create(
            allotment=allotment, item=self.pp_src, qty=Decimal("3"), cif_fc=Decimal("24"), cif_inr=Decimal("1920"),
        )
        before, _ = self.report()
        approver = get_user_model().objects.create_user(username="pivot-canonical-document")
        for kind, document in (("boe", boe), ("allotment", allotment)):
            ProductIdentificationConfirmation.objects.create(
                kind=kind, row_id=0, document_id=document.pk, import_item_id=0, source_revision=0,
                planning_item=self.foil, approval_version=0, confirmed_by=approver,
            )

        after, groups = self.report()
        before_rows = self.rows(before["grand_total"])
        after_rows = self.rows(after["grand_total"])
        pp = after_rows[(self.pp.pk, self.pp.name)]
        assert Decimal(pp["boe_used_qty"]) == Decimal(before_rows[(self.pp.pk, self.pp.name)]["boe_used_qty"])
        assert Decimal(pp["allotted_qty"]) >= Decimal("3")
        foil = after_rows[(self.foil.pk, self.foil.name)]
        assert Decimal(foil["boe_used_cif"]) == Decimal("0")
        assert Decimal(foil["allotted_cif"]) == Decimal("0")
        licence = next(row for group in groups for row in group["licenses"] if row["license_id"] == self.l1.pk)
        engine_cell = licence["items"][f"{UNATTRIBUTED_CATEGORY}:E1"]
        assert Decimal(engine_cell["boe_used_cif"]) == Decimal("40")
        assert Decimal(engine_cell["allotted_cif"]) == Decimal("24")
        assert after["global_summary"] == before["global_summary"]
        assert after["grand_total"]["summary_check"]["consistent"]

    def test_excel_total_summary_preserves_canonical_item_and_sion_identity_from_api(self):
        other_norm = self.pp.sion_norm_class
        LicenseExportItemModel.objects.filter(license=self.l3).update(norm_class=other_norm)
        leading_hsn, _ = HSCodeModel.objects.get_or_create(hs_code="00123456")
        LicenseImportItemsModel.objects.filter(pk=self.pp_src3.pk).update(hs_code=leading_hsn)

        data, _groups = self.report(sion_norm=None)
        api_rows = {row["identity_key"]: row for row in data["grand_total"]["item_summary"]}
        expected_keys = {f"{self.pp.pk}:E1", f"{self.pp.pk}:{other_norm.norm_class}", "no_item_name:E1"}
        assert expected_keys <= set(api_rows)

        response = ItemPivotReportView().export_to_excel_streaming(
            min_balance=-10 ** 9, license_status="all", sion_norm=None,
        )
        workbook = openpyxl.load_workbook(io.BytesIO(b"".join(response.streaming_content)), data_only=True)
        sheet = workbook["TOTAL_Summary"]
        identity_sheet = workbook["TOTAL_Summary_Identities"]
        assert identity_sheet.sheet_state == "hidden"
        identity_rows = [[cell.value for cell in row] for row in identity_sheet.iter_rows(min_row=2)]
        identity_lookup = {str(row[0]): row for row in identity_rows if row[0] is not None}
        assert identity_lookup[api_rows[f"{self.pp.pk}:E1"]["identity_key"]][:5] == [
            api_rows[f"{self.pp.pk}:E1"]["identity_key"], self.pp.pk, "E1", self.pp.name, "39021000",
        ]
        assert identity_lookup[api_rows[f"{self.pp.pk}:{other_norm.norm_class}"]["identity_key"]][:5] == [
            api_rows[f"{self.pp.pk}:{other_norm.norm_class}"]["identity_key"], self.pp.pk, other_norm.norm_class, self.pp.name, "00123456",
        ]
        assert identity_lookup[api_rows["no_item_name:E1"]["identity_key"]][:5] == [
            api_rows["no_item_name:E1"]["identity_key"], None, "E1", NO_ITEM_NAME_CATEGORY, "08029900, 39021000",
        ]

        headers = [cell.value for cell in sheet[1]]
        body = [[cell for cell in row] for row in sheet.iter_rows(min_row=2) if row[0].value not in (None, "")]

        exported = {}
        saw_unmapped_heading = False
        for cells in body:
            if cells[0].value == "Unmapped Items":
                saw_unmapped_heading = True
                continue
            if cells[0].value == "SUBTOTAL":
                continue
            row_key = f"{cells[0].value}:{cells[1].value}"
            exported[row_key] = cells

        expected_export_keys = {
            f"{api_rows[f'{self.pp.pk}:E1']['item_name']}:E1",
            f"{api_rows[f'{self.pp.pk}:{other_norm.norm_class}']['item_name']}:{other_norm.norm_class}",
            f"{api_rows['no_item_name:E1']['item_name']}:E1",
        }
        assert expected_export_keys <= set(exported)
        assert saw_unmapped_heading

        for key in expected_keys:
            api = api_rows[key]
            cells = exported[f"{api['item_name']}:{api['sion']}"]
            assert cells[0].value == api["item_name"]
            assert cells[1].value == api["sion"]
            assert cells[2].value == ", ".join(api["hsn_codes"])
            assert cells[2].data_type == "s"
            for field in ("total_qty", "boe_used_qty", "boe_used_cif", "balance_qty", "planned_qty", "planned_cif"):
                column = headers.index({
                    "total_qty": "TOTAL QTY",
                    "boe_used_qty": "DEBITED QTY",
                    "boe_used_cif": "DEBITED CIF",
                    "balance_qty": "BALANCE QTY",
                    "planned_qty": "PLAN QTY",
                    "planned_cif": "PLANNED CIF",
                }[field])
                assert cells[column].data_type == "n"
                assert Decimal(str(cells[column].value)) == Decimal(api[field])

        assert exported[f"{self.pp.name}:{other_norm.norm_class}"][2].value == "00123456"

    def test_boe_counted_once_and_excel_matches_the_screen(self):
        data, groups = self.report()
        pp = self.rows(data["grand_total"])[(self.pp.pk, "PP TOTALTEST")]
        assert Decimal(pp["boe_used_cif"]) == Decimal("250")  # the one BOE row, once
        response = ItemPivotReportView().export_to_excel_streaming(min_balance=-10 ** 9, license_status="all", sion_norm="E1")
        workbook = openpyxl.load_workbook(io.BytesIO(b"".join(response.streaming_content)), data_only=True)
        total = [[c.value for c in r] for r in workbook["TOTAL_Summary"].iter_rows()]
        names = [r[0] for r in total]
        assert "PP TOTALTEST" in names and "ALUMINIUM FOIL TOTALTEST" in names and NO_ITEM_NAME_CATEGORY in names
        excel_pp = next(r for r in total if r[0] == "PP TOTALTEST")
        assert Decimal(str(excel_pp[3])) == pp["license_count"] and Decimal(str(excel_pp[4])) == Decimal(pp["total_qty"])
        subtotal = next(r for r in total if r[0] == "SUBTOTAL")
        assert Decimal(str(subtotal[4])) == sum((Decimal(r["total_qty"]) for r in data["grand_total"]["item_summary"]), Decimal("0"))
        # each notification sheet's Item Summary lists the same canonical rows as its JSON projection
        for g in groups:
            sheet_rows = [[c.value for c in r] for sheet in workbook.worksheets if sheet.title != "TOTAL_Summary" for r in sheet.iter_rows()]
            for row in g["item_summary"]:
                assert any(r[0] and str(r[0]).endswith(row["item_name"]) for r in sheet_rows), row["item_name"]


    def test_default_population_includes_mitc_and_keeps_each_group_scoped(self):
        # The legacy MI constant is "NP"; MITC's code is "MI" — the API default dropped every MITC licence.
        data, groups = self.report()
        scopes = {(g["notification_number"], g["purchase_status"]["name"]): {r["license_number"] for r in g["licenses"]} for g in groups}
        assert scopes == {("N1/TEST", "Global Exim"): {"E1TOT-001"}, ("N2/TEST", "Global Exim"): {"E1TOT-002"}, ("N2/TEST", "MITC"): {"E1TOT-003"}}
        population = data["grand_total"]["summary_check"]["license_population"]
        assert any(p["purchase_status"] == "MITC" and p["license_count"] >= 1 for p in population)
        # an explicit purchase-status filter still scopes the report
        _data, only_ge = self.report(purchase_status="GE")
        assert all(g["purchase_status"]["name"] != "MITC" for g in only_ge)

    def test_item_name_valid_through_the_norms_link_is_a_mapping_not_unmapped(self):
        _data, groups = self.report()
        g2 = next(g for g in groups if any(r["license_id"] == self.l2.pk for r in g["licenses"]))
        assert (self.pp.pk, "PP TOTALTEST") in self.rows(g2)  # PP: legacy FK another norm, E1 via ItemNameModel.norms

    def test_sion_scope_cannot_resolve_an_unplanned_source_with_multiple_legacy_names(self):
        source = self.item(self.l1, 6, "Legacy multiple master names", "37", "185", names=[self.pp, self.e5_only])
        _data, groups = self.report()
        group = next(g for g in groups if any(row["license_id"] == self.l1.pk for row in g["licenses"]))
        rows = self.rows(group)
        assert Decimal(rows[(self.pp.pk, self.pp.name)]["total_qty"]) == Decimal("1000")
        assert any(record["import_item_id"] == source.pk for record in rows[(None, NO_ITEM_NAME_CATEGORY)]["source_records"])

    def test_parent_retains_usage_with_missing_planning_target(self):
        own = BillOfEntryModel.objects.create(company=self.company, bill_of_entry_number="E1TOT-PP", bill_of_entry_date=date.today(),
                                              exchange_rate=Decimal("80"), product_name="PP")
        BillOfEntryModel.objects.filter(pk=own.pk).update(planning_target_item=self.pp, planning_mapping_status="MAPPED_EXPLICIT")
        RowDetails.objects.create(bill_of_entry=own, sr_number=self.pp_src, transaction_type=DEBIT, qty=Decimal("2"), cif_fc=Decimal("10"),
                                  cif_inr=Decimal("800"))
        boe = BillOfEntryModel.objects.create(company=self.company, bill_of_entry_number="E1TOT-NOTARGET", bill_of_entry_date=date.today(),
                                              exchange_rate=Decimal("80"), product_name="FOIL")
        BillOfEntryModel.objects.filter(pk=boe.pk).update(planning_target_item=self.foil, planning_mapping_status="MAPPED_EXPLICIT")
        RowDetails.objects.create(bill_of_entry=boe, sr_number=self.pp_src, transaction_type=DEBIT, qty=Decimal("5"), cif_fc=Decimal("40"),
                                  cif_inr=Decimal("3200"))
        _data, groups = self.report()
        g1 = next(g for g in groups if any(r["license_id"] == self.l1.pk for r in g["licenses"]))
        rows = self.rows(g1)
        parent = rows[(self.pp.pk, self.pp.name)]
        assert any(record.get("record_id") == boe.pk for record in parent["source_records"])
        rec = g1["reconciliation"]["not_attributed_records"][0]
        assert (rec["reason"], rec["planning_target_item_id"]) == ("target_not_planned", self.foil.pk)
        assert Decimal(rows[(None, NO_ITEM_NAME_CATEGORY)]["boe_used_cif"]) == 0  # never relabelled as a missing mapping
        assert g1["reconciliation"]["reconciled"]

    def test_units_are_reported_and_never_silently_mixed(self):
        LicenseImportItemsModel.objects.filter(pk=self.pp_src3.pk).update(unit="mt")
        data, _groups = self.report()
        pp = self.rows(data["grand_total"])[(self.pp.pk, "PP TOTALTEST")]
        assert pp["mixed_units"] is True and set(pp["units"]) == {"KG", "MT"}
        foil = self.rows(data["grand_total"])[(self.foil.pk, "ALUMINIUM FOIL TOTALTEST")]
        assert foil["mixed_units"] is False

    def test_zero_entitlement_part_pools_its_usage_into_the_shared_balance(self):
        # Opus round 4 (M1): cell entitlement 100, part A debit 20, part B (same source, entitlement 0) debit 30 → the
        # cell's available 50 must be the parts' available too, and B is not an over-use of an entitlement it lacks.
        src = [{"import_item_id": 1}]
        part = lambda cid, total, debit: {"canonical_item_id": cid, "item_name": f"I{cid}", "sion": "E1", "total_qty": total,
                                           "adjusted_total_qty": total, "debited_qty": debit, "allotted_qty": "0", "boe_used_cif": "0",
                                           "allotted_cif": "0", "source_items": src}
        cell = {"canonical_item_id": 1, "item_name": "I1", "sion": "E1", "adjusted_total_qty": "100", "debited_qty": "50",
                "identity_parts": [part(1, "100", "20"), part(2, "0", "30")]}
        rows = {r["canonical_item_id"]: r for r in project_item_summary([{"license_id": 1, "items": {"K:E1": cell}}])["item_summary"]}
        assert Decimal(rows[1]["available_qty"]) + Decimal(rows[2]["available_qty"]) == Decimal("50")
        assert Decimal(rows[2]["over_utilized_qty"]) == 0 and Decimal(rows[1]["over_utilized_qty"]) == 0

    def test_unattributed_adjustments_keep_the_engine_net(self):
        cell = {
            "unattributed": True, "item_name": UNATTRIBUTED_CATEGORY, "sion": "E1",
            "debited_qty": "8", "boe_used_cif": "8",
            "unattributed_records": [
                {"kind": "BOE", "record_id": 101, "qty": "10", "cif_fc": "10"},
                {"kind": "BOE", "record_id": 102, "qty": "-2", "cif_fc": "-2"},
            ],
        }
        identities = ReportingIdentities(sources={}, names={7: "Canonical item"})
        rows = project_item_summary(
            [{"license_id": 1, "items": {"unattributed": cell}}], reporting_identities=identities,
        )["item_summary"]
        assert len(rows) == 1 and rows[0]["canonical_item_id"] is None
        assert Decimal(rows[0]["boe_used_qty"]) == Decimal("8")
        assert Decimal(rows[0]["boe_used_cif"]) == Decimal("8")

    def test_summary_check_compares_the_projection_with_the_licence_cells(self):
        data, _groups = self.report()
        metrics = data["grand_total"]["summary_check"]["metrics"]
        assert all(Decimal(m["difference_to_cells"]) == 0 for k, m in metrics.items() if "difference_to_cells" in m)
        assert {"total_qty", "boe_used_cif", "planned_cif"} <= {k for k, m in metrics.items() if "licence_detail_cells" in m}
