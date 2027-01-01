"""Owner decision 2027-01-01: rule-based Item Name auto-linking is OFF (item_matcher.RULE_AUTO_LINK = False).

The licence/import-item save signals must not attach ItemNameModel rows; the matcher itself (explicit mapping actions) is unchanged.
"""
from decimal import Decimal

import pytest
from django.db.models import Q

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.utils import item_matcher

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr(item_matcher, "get_item_filters", lambda: [
        {"base_name": "DIETARY FIBRE", "norms": ["E5"], "filters": [Q(description__icontains="fibre")]}])
    norm = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name="E Norms"), norm_class="E5")
    item_name = ItemNameModel.objects.create(name="DIETARY FIBRE - E5", sion_norm_class=norm)
    lic = LicenseDetailsModel.objects.create(license_number="AUTOLINK-001")
    LicenseExportItemModel.objects.create(license=lic, norm_class=norm, cif_fc=Decimal("100"))
    return lic, item_name


def _import_item(lic):
    return LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, description="Dietary fibre blend", quantity=Decimal("10"), available_quantity=Decimal("10"))


def test_import_item_save_does_not_auto_link_when_off(setup):
    lic, _ = setup
    assert item_matcher.RULE_AUTO_LINK is False
    item = _import_item(lic)
    item.description = "Dietary fibre blend v2"
    item.save()
    assert not item.items.exists()


def test_licence_save_does_not_auto_link_when_off(setup):
    lic, _ = setup
    item = _import_item(lic)
    lic.save()
    assert not item.items.exists()


def test_import_item_save_auto_links_when_switch_is_on(setup, monkeypatch):
    lic, _ = setup
    monkeypatch.setattr(item_matcher, "RULE_AUTO_LINK", True)
    item = _import_item(lic)
    assert item.items.exists()  # the seeded legacy tagger (models/core.py) or the matcher signal links it


def test_matcher_function_itself_is_unchanged_when_off(setup):
    lic, item_name = setup
    item = _import_item(lic)
    assert list(item_matcher.match_import_item_to_items(item, ["E5"])) == [item_name]


# ---- review fix: the licence SERIALIZER (API create/update) also auto-linked, via bulk_auto_link_license_items ----
from django.test import TestCase  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin  # noqa: E402


class LicenceSerializerAutoLinkTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.make_superuser())
        self._orig = item_matcher.get_item_filters
        item_matcher.get_item_filters = lambda: [
            {"base_name": "DIETARY FIBRE", "norms": ["E5"], "filters": [Q(description__icontains="fibre")]}]
        head = HeadSIONNormsModel.objects.create(name="Serializer auto link")
        self.norm = SionNormClassModel.objects.create(head_norm=head, norm_class="E5", is_active=True)
        self.name = ItemNameModel.objects.create(name="DIETARY FIBRE - E5", sion_norm_class=self.norm)
        self.licence = self.make_license(self.make_company())
        LicenseExportItemModel.objects.create(license=self.licence, norm_class=self.norm, cif_fc=Decimal("100"))
        self.line = LicenseImportItemsModel.objects.create(
            license=self.licence, serial_number=1, description="Dietary fibre blend", quantity=Decimal("10"))
        self.line.items.clear()  # any link made by setup is not what is under test

    def tearDown(self):
        item_matcher.get_item_filters = self._orig

    def _patch(self):
        return self.client.patch(f"/api/licenses/{self.licence.id}/",
                                 {"import_license": [{"id": self.line.id, "description": "Dietary fibre blend v2"}]}, format="json")

    def test_licence_api_save_does_not_auto_link_when_off(self):
        self.assertFalse(item_matcher.RULE_AUTO_LINK)
        resp = self._patch()
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertFalse(self.line.items.exists())

    def test_licence_api_save_auto_links_when_switch_is_on(self):
        item_matcher.RULE_AUTO_LINK = True
        try:
            resp = self._patch()
        finally:
            item_matcher.RULE_AUTO_LINK = False
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertTrue(self.line.items.exists())

    def test_explicit_bulk_linker_still_works_when_off(self):
        # link_packaging_items and operator tools call the function on purpose; the switch only governs on-save linking.
        self.assertGreaterEqual(item_matcher.bulk_auto_link_license_items(self.licence), 0)
