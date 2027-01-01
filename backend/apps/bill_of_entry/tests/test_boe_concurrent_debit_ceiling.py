"""Increment 3: the individual-mode CIF ceiling is re-checked under lock at save time (check-then-act race)."""
from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.bill_of_entry.models import RowDetails
from apps.bill_of_entry.serializers import BillOfEntrySerializer
from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin
from apps.license.models import LicenseExportItemModel


class BoeConcurrentDebitCeilingTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        lic = self.make_license(self.company)
        lic.individual_item_cif_override = True
        lic.save(update_fields=["individual_item_cif_override"])
        LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("1000"))
        self.item = self.make_item(lic)
        self.item.cif_fc = Decimal("100.00")
        self.item.save(update_fields=["cif_fc"])

    def _serializer(self, number, cif_fc):
        return BillOfEntrySerializer(data={
            "company": self.company.pk, "bill_of_entry_number": number, "bill_of_entry_date": date(2027, 1, 1).isoformat(),
            "exchange_rate": "84.50",
            "item_details": [{"sr_number": self.item.pk, "transaction_type": "D", "cif_inr": str(Decimal(cif_fc) * 84), "cif_fc": cif_fc, "qty": "1.000"}],
        })

    def test_second_request_is_refused_when_competitor_consumed_the_balance(self):
        a, b = self._serializer("8880001", "60.00"), self._serializer("8880002", "60.00")
        assert a.is_valid(), a.errors
        assert b.is_valid(), b.errors  # both pass validation: each sees 100 available
        a.save()
        with self.assertRaises(ValidationError):
            b.save()
        debited = sum(r.cif_fc for r in RowDetails.objects.filter(sr_number=self.item, transaction_type="D"))
        assert debited == Decimal("60.00")

    def test_update_is_refused_when_competitor_consumed_the_balance(self):
        boe_a, boe_b = self.make_boe(self.company, "8880101"), self.make_boe(self.company, "8880102")
        self.make_debit_row(boe_a, self.item, Decimal("10.00"))
        row_b = self.make_debit_row(boe_b, self.item, Decimal("10.00"))
        s = BillOfEntrySerializer(boe_b, partial=True, data={"item_details": [{
            "id": row_b.pk, "sr_number": self.item.pk, "transaction_type": "D",
            "cif_inr": "5880.00", "cif_fc": "70.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors  # ledger 20/100 -> 80 available, 70 fits
        self.make_debit_row(self.make_boe(self.company, "8880103"), self.item, Decimal("50.00"))  # competitor commits
        with self.assertRaises(ValidationError):
            s.save()
        row_b.refresh_from_db()
        assert row_b.cif_fc == Decimal("10.00")

    def test_update_up_to_full_available_saves_p021(self):
        boe = self.make_boe(self.company, "8880201")
        row = self.make_debit_row(boe, self.item, Decimal("10.00"))
        s = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
            "id": row.pk, "sr_number": self.item.pk, "transaction_type": "D",
            "cif_inr": "8400.00", "cif_fc": "100.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors
        s.save()
        row.refresh_from_db()
        assert row.cif_fc == Decimal("100.00")

    def test_update_above_full_available_is_still_rejected(self):
        boe = self.make_boe(self.company, "8880301")
        row = self.make_debit_row(boe, self.item, Decimal("10.00"))
        s = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
            "id": row.pk, "sr_number": self.item.pk, "transaction_type": "D",
            "cif_inr": "8484.00", "cif_fc": "101.00", "qty": "1.000"}]})
        assert not s.is_valid() and "cif_fc" in str(s.errors)

    def test_licence_pool_is_reread_under_lock_when_it_is_the_binding_limit(self):
        # Review finding 1: the licence balance was memoised on the licence object at validation time.
        from apps.license.models import LicenseExportItemModel
        LicenseExportItemModel.objects.filter(license=self.item.license).update(cif_fc=Decimal("100"))
        self.item.cif_fc = Decimal("1000.00")  # per-item ceiling is loose; the licence pool (100) binds
        self.item.save(update_fields=["cif_fc"])
        a, b = self._serializer("8880401", "60.00"), self._serializer("8880402", "60.00")
        assert a.is_valid(), a.errors
        assert b.is_valid(), b.errors
        a.save()
        with self.assertRaises(ValidationError):
            b.save()

    def test_editing_a_credit_row_is_not_capped_by_the_debit_ceiling(self):
        # Review finding 2. transaction_type is not a serializer field, so credits exist only as persisted rows
        # (ledger/import); editing one by id must not be treated as a debit.
        boe = self.make_boe(self.company, "8880501")
        row = RowDetails.objects.create(bill_of_entry=boe, sr_number=self.item, transaction_type="C",
                                        qty=Decimal("1"), cif_fc=Decimal("10.00"), cif_inr=Decimal("840.00"))
        s = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
            "id": row.pk, "sr_number": self.item.pk, "cif_inr": "12600.00", "cif_fc": "150.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors
        s.save()
        row.refresh_from_db()
        assert row.cif_fc == Decimal("150.00") and row.transaction_type == "C"

    def test_unchanged_frozen_row_is_not_rechecked(self):
        # Review finding 3: frozen rows are skipped on save, so validation must not refuse them either.
        boe = self.make_boe(self.company, "8880601")
        row = self.make_debit_row(boe, self.item, Decimal("100.00"))
        RowDetails.objects.filter(pk=row.pk).update(is_frozen=True)
        s = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
            "id": row.pk, "sr_number": self.item.pk, "transaction_type": "D",
            "cif_inr": "8400.00", "cif_fc": "100.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors
        s.save()

    # ---- review items 4-6 ----
    def _second_item(self, cif_fc="1000.00", licence=None):
        from apps.license.models import LicenseExportItemModel
        lic = licence or self.make_license(self.company)
        if licence is None:
            lic.individual_item_cif_override = True
            lic.save(update_fields=["individual_item_cif_override"])
            LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("1000"))
        it = self.make_item(lic, serial_number=2 if licence else 1)
        it.cif_fc = Decimal(cif_fc)
        it.save(update_fields=["cif_fc"])
        return it

    def test_update_prelocks_all_licences_first_in_pk_order(self):
        # Item 4: opposite-order payloads must not take licence locks in opposite orders (deadlock).
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        other = self._second_item()
        boe = self.make_boe(self.company, "8880701")
        rows = [self.make_debit_row(boe, it, Decimal("1.00")) for it in (self.item, other)]
        payload = [{"id": r.pk, "sr_number": r.sr_number_id, "transaction_type": "D", "cif_inr": "84.00", "cif_fc": "1.00", "qty": "1.000"}
                   for r in reversed(rows)]  # reverse pk order
        s = BillOfEntrySerializer(boe, partial=True, data={"item_details": payload})
        assert s.is_valid(), s.errors
        with CaptureQueriesContext(connection) as ctx:
            s.save()
        locks = [q["sql"] for q in ctx.captured_queries if "FOR UPDATE" in q["sql"] and '"license_licensedetailsmodel"' in q["sql"]]
        # Later single-row locks come from balance signals on rows this transaction already holds.
        assert locks and "ORDER BY" in locks[0] and " IN (" in locks[0], locks[:1]

    def test_create_checks_rows_cumulatively_across_items_of_one_licence(self):
        # Item 5: two rows, each within its own loose ceiling, together exceed the licence pool (100).
        from apps.license.models import LicenseExportItemModel
        LicenseExportItemModel.objects.filter(license=self.item.license).update(cif_fc=Decimal("100"))
        self.item.cif_fc = Decimal("1000.00")
        self.item.save(update_fields=["cif_fc"])
        it2 = self._second_item(licence=self.item.license)
        s = BillOfEntrySerializer(data={
            "company": self.company.pk, "bill_of_entry_number": "8880801", "bill_of_entry_date": date(2027, 1, 1).isoformat(),
            "exchange_rate": "84.50",
            "item_details": [
                {"sr_number": self.item.pk, "transaction_type": "D", "cif_inr": "5070.00", "cif_fc": "60.00", "qty": "1.000"},
                {"sr_number": it2.pk, "transaction_type": "D", "cif_inr": "5070.00", "cif_fc": "60.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors
        with self.assertRaises(ValidationError):
            s.save()
        assert not RowDetails.objects.filter(bill_of_entry__bill_of_entry_number="8880801").exists()  # rolled back

    def test_replayed_create_does_not_overwrite_a_frozen_row(self):
        # Item 6: update() skips frozen rows; a replayed create must too (above the ceiling it used to raise).
        s = self._serializer("8880901", "10.00")
        assert s.is_valid(), s.errors
        boe = s.save()
        RowDetails.objects.filter(bill_of_entry=boe).update(is_frozen=True)
        data = dict(s.validated_data)
        data["item_details"] = [dict(r, cif_fc=Decimal("1000.00"), cif_inr=Decimal("84000.00")) for r in s.validated_data["item_details"]]
        s.create(data)
        assert RowDetails.objects.get(bill_of_entry=boe).cif_fc == Decimal("10.00")
