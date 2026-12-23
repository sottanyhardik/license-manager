"""A planning group name is an Item Pivot header only: it never renames items nor changes any total."""
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from apps.core.constants import GE
from apps.core.models import (CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemNameChildMembership, ItemNameModel,
                              ItemNameNormMembership, NotificationNumber, PurchaseStatus, SionNormClassModel)
from apps.license.api.views.item_pivot_report import ItemPivotReportView
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.services.group_membership_sync import sync_group_members
from apps.license.services.planning_group_labels import group_labels


class GroupHeaderTests(TestCase):
    def setUp(self):
        self.company = CompanyModel.objects.create(iec="PGHDR", name="Group Header Exporter")
        self.status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
        head = HeadSIONNormsModel.objects.create(name="group header")
        self.sion, _ = SionNormClassModel.objects.get_or_create(norm_class="E1", defaults={"head_norm": head, "is_active": True})
        self.sion2, _ = SionNormClassModel.objects.get_or_create(norm_class="E2", defaults={"head_norm": head, "is_active": True})
        self.hsn, _ = HSCodeModel.objects.get_or_create(hs_code="04069000")
        mk = lambda n: ItemNameModel.objects.get_or_create(name=n, defaults={"sion_norm_class": self.sion})[0]
        self.cheese, self.cream, self.butter, self.milk = mk("CHEESE PGH"), mk("CREAM PGH"), mk("BUTTER PGH"), mk("MILK PGH")
        code, _ = NotificationNumber.objects.get_or_create(code="PGH/1", defaults={"label": "PGH/1"})
        self.lic = LicenseDetailsModel.objects.create(
            license_number="PGH-001", license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=60),
            exporter=self.company, purchase_status=self.status, notification_number=code)
        LicenseExportItemModel.objects.create(license=self.lic, norm_class=self.sion, cif_fc=Decimal("10000"))
        for serial, item, qty, cif in ((1, self.cheese, "1000", "5000"), (2, self.cream, "400", "2000")):
            src = LicenseImportItemsModel.objects.create(license=self.lic, serial_number=serial, hs_code=self.hsn, description=item.name,
                                                         quantity=Decimal(qty), available_quantity=Decimal(qty), cif_fc=Decimal(cif))
            src.items.set([item])
            LicenseItemPlan.objects.create(license=self.lic, import_item=src, item_name=item, planned_quantity=Decimal("100"),
                                           planned_cif_fc=Decimal("500"),
                                           allocation_provenance={"strategy": "STANDARD", "source_item_ids": [src.pk], "sion": "E1"})

    def report(self):
        return ItemPivotReportView().generate_report(min_balance=-10 ** 9, license_status="all", sion_norm="E1")

    def cells(self, data):
        return [c for g in data["notification_groups"] for r in g["licenses"] if r["license_id"] == self.lic.pk for c in r["items"].values()]

    def test_labels_for_parent_and_children_ambiguous_and_childless(self):
        sync_group_members(self.sion, self.cheese, [self.cream, self.butter])
        lone = ItemNameNormMembership.objects.create(norm=self.sion, parent=self.milk)  # no children: skipped
        labels = group_labels([self.sion.pk])
        gid = ItemNameNormMembership.objects.get(norm=self.sion, parent=self.cheese).pk
        want = {"planning_group_id": gid, "planning_group_name": "CHEESE PGH BUTTER PGH CREAM PGH GROUP"}
        assert labels[(self.sion.pk, self.cheese.pk)] == labels[(self.sion.pk, self.cream.pk)] == labels[(self.sion.pk, self.butter.pk)] == want
        assert (self.sion.pk, self.milk.pk) not in labels and lone.pk != gid
        # cream also a child of MILK's group in the same SION -> ambiguous, omitted
        sync_group_members(self.sion, self.milk, [self.cream])
        labels = group_labels([self.sion.pk])
        assert (self.sion.pk, self.cream.pk) not in labels and (self.sion.pk, self.butter.pk) in labels
        assert group_labels([self.sion2.pk]) == {}

    def test_pivot_carries_header_without_changing_identity_or_totals(self):
        before = self.report()
        sync_group_members(self.sion, self.cheese, [self.cream])
        after = self.report()
        # matrix cells are category columns that may merge items; each item's own identity part carries its header
        names = {p["item_name"]: p for c in self.cells(after) for p in c.get("identity_parts", [])}
        for n in ("CHEESE PGH", "CREAM PGH"):
            assert names[n]["planning_group_name"] == "CHEESE PGH CREAM PGH GROUP", names[n]["planning_group_name"]
        ids = lambda d: {p["canonical_item_id"] for c in self.cells(d) for p in c.get("identity_parts", [])}
        assert ids(after) == ids(before) >= {self.cheese.pk, self.cream.pk}
        assert all(c["planning_group_name"] is None for c in self.cells(before))
        rows = {r["item_name"]: r for r in after["grand_total"]["item_summary"]}
        assert rows["CHEESE PGH"]["planning_group_id"] == rows["CREAM PGH"]["planning_group_id"] is not None
        strip = lambda d: [{k: v for k, v in r.items() if not k.startswith("planning_group")} for r in d["grand_total"]["item_summary"]]
        # grand totals (quantity and CIF) identical with the membership deactivated
        ItemNameChildMembership.objects.update(is_active=False)
        assert strip(self.report()) == strip(after)

    def test_line_linked_to_group_parent_and_member_counts_once_under_the_parent(self):
        sync_group_members(self.sion, self.cheese, [self.butter])  # BUTTER sorts (and is listed) before CHEESE
        src = LicenseImportItemsModel.objects.create(license=self.lic, serial_number=9, hs_code=self.hsn, description="both",
                                                     quantity=Decimal("50"), available_quantity=Decimal("50"), cif_fc=Decimal("10"))
        src.items.set([self.cheese, self.butter])
        columns = [i["item_name"] for i in self.report()["items"]
                   if any(x["import_item_id"] == src.pk for lic in i["licenses"] for x in lic["source_items"])]
        assert columns == ["CHEESE PGH"]  # one identity (the parent), never one column per linked name
        summary = {r["item_name"] for r in self.report()["grand_total"]["item_summary"]}
        assert "CHEESE PGH" in summary and not any(n.startswith("NOT ATTRIBUTED") for n in summary)

    def test_not_planned_record_lists_the_licence_items_with_its_own_line_first(self):
        from datetime import datetime
        from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
        src = LicenseImportItemsModel.objects.get(license=self.lic, serial_number=2)  # planned for CREAM
        boe = BillOfEntryModel.objects.create(company=self.company, bill_of_entry_number="NP1", bill_of_entry_date=datetime.now().date(),
                                              exchange_rate=Decimal("84.5"), planning_target_item=self.milk)  # MILK is planned nowhere
        RowDetails.objects.create(bill_of_entry=boe, sr_number=src, transaction_type="D", cif_inr=Decimal("30") * 845,
                                  cif_fc=Decimal("30"), qty=Decimal("30"))
        records = []

        def walk(node):
            if isinstance(node, dict):
                records.extend(node.get("not_attributed_records", []))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        walk(self.report())
        record = next(r for r in records if r.get("reference") == "NP1")
        assert record["reason"] == "target_not_planned" and record["license_number"] == "PGH-001"
        assert record["line_item_names"] == ["CREAM PGH"] and record["hsn_code"] == "04069000"
        assert [i["name"] for i in record["line_items"]] == ["CREAM PGH"] and isinstance(record["line_items"][0]["id"], int)
        assert [(o["name"], o["on_line"]) for o in record["licence_items"]] == [("CREAM PGH", True), ("CHEESE PGH", False)]

    def test_shared_source_shares_add_up_even_when_the_cells_first_plan_has_its_own_source(self):
        """Regression (ALUMINIUM FOIL 0311053378): plan A on its own source, then B and C sharing one source, all in one cell.
        B's and C's apportioned shares must sum to the shared source; the cell must not read as over-planned."""
        def source(serial, qty):
            return LicenseImportItemsModel.objects.create(license=self.lic, serial_number=serial, hs_code=self.hsn, description="packing",
                                                          quantity=Decimal(qty), available_quantity=Decimal(qty), cif_fc=Decimal("100"))
        own, shared = source(7, "500"), source(8, "1000")
        for src, qty in ((own, "500"), (shared, "600"), (shared, "400")):
            LicenseItemPlan.objects.create(license=self.lic, import_item=src, item_name=self.milk, planned_quantity=Decimal(qty), planned_cif_fc=Decimal("50"),
                                           allocation_provenance={"strategy": "STANDARD", "source_item_ids": [src.pk], "sion": "E1"})
        cell = next(c for c in self.cells(self.report()) if any(x["import_item_id"] == shared.pk for x in c["source_items"]))
        assert cell["total_qty"] == "1500.000", cell["total_qty"]  # 500 + the shared 1000 (its two shares add up)
        assert not cell.get("is_over_planned")

    def test_debit_targeting_a_collapsed_share_is_listed_as_a_split_without_moving_the_totals(self):
        from datetime import datetime
        from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
        sync_group_members(self.sion, self.cheese, [self.butter])
        src = LicenseImportItemsModel.objects.create(license=self.lic, serial_number=9, hs_code=self.hsn, description="both",
                                                     quantity=Decimal("500"), available_quantity=Decimal("500"), cif_fc=Decimal("100"))
        src.items.set([self.cheese, self.butter])
        for number, target, qty in (("SPLIT1", self.butter, "30"), ("SPLIT2", self.cheese, "20")):
            boe = BillOfEntryModel.objects.create(company=self.company, bill_of_entry_number=number, bill_of_entry_date=datetime.now().date(),
                                                  exchange_rate=Decimal("84.5"), planning_target_item=target)
            RowDetails.objects.create(bill_of_entry=boe, sr_number=src, transaction_type="D", cif_inr=Decimal(qty) * 845,
                                      cif_fc=Decimal(qty), qty=Decimal(qty))
        row = next(r for r in self.report()["grand_total"]["item_summary"] if r["item_name"] == "CHEESE PGH")
        assert row["boe_used_qty"] == "50.000"  # both debits stay in the parent's totals
        assert [(s["name"], s["debited_qty"], s["boe_used_cif"]) for s in row["debit_splits"]] == [("CHEESE PGH", "20.000", "20.00"), ("BUTTER PGH", "30.000", "30.00")]

    def test_one_column_per_item_name_whatever_the_description_category_of_its_lines(self):
        """Unplanned lines of one Item Name that classify into different categories share ONE column (key ITEM:<id>:<sion>)."""
        other_hsn, _ = HSCodeModel.objects.get_or_create(hs_code="04011000")
        for serial, hsn, text in ((5, self.hsn, "full cream milk"), (6, other_hsn, "skimmed milk powder")):
            src = LicenseImportItemsModel.objects.create(license=self.lic, serial_number=serial, hs_code=hsn, description=text,
                                                         quantity=Decimal("10"), available_quantity=Decimal("10"), cif_fc=Decimal("5"))
            src.items.set([self.milk])
        keys = {key for row in self.report()["groups"][0]["licenses"] for key, cell in row["items"].items()
                if cell.get("canonical_item_id") == self.milk.pk}
        assert keys == {f"ITEM:{self.milk.pk}:E1"}

    def test_one_source_planned_for_two_item_names_is_counted_once(self):
        """Two STANDARD plans of different Item Names on ONE source line share a cell: the source entitlement is not doubled."""
        other_hsn, _ = HSCodeModel.objects.get_or_create(hs_code="04011000")
        shared = LicenseImportItemsModel.objects.create(license=self.lic, serial_number=7, hs_code=other_hsn, description="shared packing",
                                                        quantity=Decimal("300"), available_quantity=Decimal("300"), cif_fc=Decimal("90"))
        shared.items.set([self.cheese])
        for item in (self.cheese, self.cream):
            LicenseItemPlan.objects.create(license=self.lic, import_item=shared, item_name=item, planned_quantity=Decimal("10"),
                                           planned_cif_fc=Decimal("5"),
                                           allocation_provenance={"strategy": "STANDARD", "source_item_ids": [shared.pk], "sion": "E1"})
        row = self.report()["groups"][0]["licenses"][0]
        cells_with_shared = [c for c in row["items"].values() if any(s["import_item_id"] == shared.pk for s in c.get("source_items", []))]
        assert len(cells_with_shared) == 1  # one cell carries the shared source, so its 300 is counted once
        assert sum(Decimal(c["adjusted_total_qty"]) for c in row["items"].values()) == Decimal("1000") + Decimal("400") + Decimal("300")

    def test_editing_members_never_renames_items(self):
        names = dict(ItemNameModel.objects.values_list("pk", "name"))
        sync_group_members(self.sion, self.cheese, [self.cream, self.butter])
        sync_group_members(self.sion, self.cheese, [self.butter])
        sync_group_members(self.sion, self.cheese, [])
        assert dict(ItemNameModel.objects.values_list("pk", "name")) == names


class RuleNameGroupTests(TestCase):
    """The rule name is the group name for a rule that plans several items (e.g. RUTILE over RUTILE + RUTILE 3.5)."""

    def test_unit_value_rule_name_labels_all_its_items(self):
        from apps.license.models import SionPlanningRule, SionPlanningUnitValueRow
        head = HeadSIONNormsModel.objects.create(name="rule group")
        sion = SionNormClassModel.objects.create(head_norm=head, norm_class="RG1", is_active=True)
        rutile, rutile35, other = (ItemNameModel.objects.create(name=n, sion_norm_class=sion) for n in ("RG RUTILE", "RG RUTILE 3.5", "RG OTHER"))
        rule = SionPlanningRule.objects.create(sion=sion, name="RUTILE", strategy="SPLIT_BY_UNIT_VALUE", unit="KG",
                                               max_unit_price=Decimal("3.50"), priority=1, expression={})
        for item, lo, hi in ((rutile, "0", "2.50"), (rutile35, "2.50", "3.50")):
            SionPlanningUnitValueRow.objects.create(rule=rule, import_item=item, min_unit_price=Decimal(lo), max_unit_price=Decimal(hi), preferred_unit_price=Decimal(hi))
        labels = group_labels([sion.pk])
        want = {"planning_group_id": rule.pk, "planning_group_name": "RUTILE"}
        assert labels[(sion.pk, rutile.pk)] == labels[(sion.pk, rutile35.pk)] == want
        assert (sion.pk, other.pk) not in labels
        assert ItemNameModel.objects.get(pk=rutile.pk).name == "RG RUTILE"  # item names untouched

    def test_category_column_named_like_a_multi_item_rule_gets_the_rule_name(self):
        from apps.license.models import SionPlanningRule, SionPlanningUnitValueRow
        from apps.license.services.planning_group_labels import category_labels
        head = HeadSIONNormsModel.objects.create(name="rule cat")
        sion = SionNormClassModel.objects.create(head_norm=head, norm_class="RC1", is_active=True)
        a, b = (ItemNameModel.objects.create(name=n, sion_norm_class=sion) for n in ("RC RUTILE", "RC RUTILE 3.5"))
        rule = SionPlanningRule.objects.create(sion=sion, name="rutile", strategy="SPLIT_BY_UNIT_VALUE", unit="KG",
                                               max_unit_price=Decimal("3.50"), priority=1, expression={})
        for item, lo, hi in ((a, "0", "2.50"), (b, "2.50", "3.50")):
            SionPlanningUnitValueRow.objects.create(rule=rule, import_item=item, min_unit_price=Decimal(lo), max_unit_price=Decimal(hi), preferred_unit_price=Decimal(hi))
        labels = category_labels([sion.pk])
        assert labels[(sion.pk, "RUTILE")] == {"planning_group_id": rule.pk, "planning_group_name": "rutile"}
        assert (sion.pk, "OTHER") not in labels
