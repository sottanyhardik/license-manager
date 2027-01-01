"""Increment 3 item 7: trade re-checks the individual-mode CIF ceiling under item+licence locks (check-then-act race)."""
from datetime import date
from decimal import Decimal

import pytest
from rest_framework.exceptions import ValidationError

from apps.core.models import CompanyModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.trade.serializers import LicenseTradeSerializer


@pytest.mark.django_db
class TestTradeConcurrentCeiling:
    def _setup(self):
        self.seller = CompanyModel.objects.create(name="Race seller", iec="0000000011")
        self.buyer = CompanyModel.objects.create(name="Race buyer", iec="0000000012")
        self.lic = LicenseDetailsModel.objects.create(license_number="RACE-TRADE-1", individual_item_cif_override=True)
        LicenseExportItemModel.objects.create(license=self.lic, cif_fc=Decimal("100"))  # licence pool 100
        self.item = LicenseImportItemsModel.objects.create(
            license=self.lic, serial_number=1, quantity=Decimal("1000.000"), available_quantity=Decimal("1000.000"),
            cif_fc=Decimal("1000.00"))  # loose per-item ceiling: the licence pool binds

    def _ser(self, invoice, cif_fc="60.00", item=None):
        return LicenseTradeSerializer(data={
            "direction": "SALE", "license_type": "DFIA", "from_company": self.seller.pk, "to_company": self.buyer.pk,
            "invoice_number": invoice, "invoice_date": date(2027, 1, 1).isoformat(),
            "lines": [{"sr_number": (item or self.item).pk, "mode": "QTY", "qty_kg": "1.000", "cif_fc": cif_fc, "amount_inr": "10.00"}],
        })

    def test_create_second_request_refused_when_competitor_consumed_the_pool(self):
        self._setup()
        a, b = self._ser("RACE/2026-27/0001"), self._ser("RACE/2026-27/0002")
        assert a.is_valid(), a.errors
        assert b.is_valid(), b.errors  # both see 100 available
        a.save()
        with pytest.raises(ValidationError):
            b.save()

    def _update_ser(self, trade, line, cif_fc):
        return LicenseTradeSerializer(trade, partial=True, data={"lines": [{
            "id": line.pk, "sr_number": self.item.pk, "mode": "QTY", "qty_kg": "1.000", "cif_fc": cif_fc, "amount_inr": "10.00"}]})

    def test_update_refused_when_competitor_consumed_the_pool(self):
        self._setup()
        base = self._ser("RACE/2026-27/0101", "10.00")
        assert base.is_valid(), base.errors
        trade = base.save()
        line = trade.lines.get()
        upd = self._update_ser(trade, line, "70.00")
        assert upd.is_valid(), upd.errors  # pool 100, ledger 10 -> 90 available
        comp = self._ser("RACE/2026-27/0102", "50.00")
        assert comp.is_valid(), comp.errors
        comp.save()  # competitor commits: ledger 60, 40 left (+10 addback = 50 < 70)
        with pytest.raises(ValidationError):
            upd.save()
        line.refresh_from_db()
        assert line.cif_fc == Decimal("10.00")

    def test_update_within_ceiling_still_saves(self):
        self._setup()
        base = self._ser("RACE/2026-27/0201", "10.00")
        assert base.is_valid(), base.errors
        trade = base.save()
        line = trade.lines.get()
        upd = self._update_ser(trade, line, "90.00")
        assert upd.is_valid(), upd.errors
        upd.save()
        line.refresh_from_db()
        assert line.cif_fc == Decimal("90.00")

    def test_force_save_bypasses_the_recheck(self):
        self._setup()
        a = self._ser("RACE/2026-27/0301", "100.00")
        assert a.is_valid(), a.errors
        a.save()
        data = self._ser("RACE/2026-27/0302", "60.00").initial_data | {"_force_save": True}
        b = LicenseTradeSerializer(data=data)
        assert b.is_valid(), b.errors
        b.save()  # pool exhausted, but force-save is the documented opt-out
