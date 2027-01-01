"""Increment 3: a genuinely hidden BOE cannot be un-hidden or re-stamped through any invoice_no writer (audit C-06)."""
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient
from django.test import TestCase

from apps.bill_of_entry.models import OTH_INVOICE_MARKER, BillOfEntryModel
from apps.bill_of_entry.services.boe_service import hide_boe, restore_boe, update_invoice_no
from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin


class HiddenBoeGuardTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.user = self.make_user()
        self.boe = self.make_boe(self.company, invoice_no="OLD-1")
        hide_boe(self.boe, user=self.user, reason="previous owner")
        self.boe.refresh_from_db()
        assert self.boe.invoice_no == OTH_INVOICE_MARKER

    def test_service_refuses_to_overwrite_hidden_boe(self):
        with self.assertRaises(ValidationError):
            update_invoice_no(self.boe, "LM/2026-27/0001")
        self.boe.refresh_from_db()
        assert self.boe.invoice_no == OTH_INVOICE_MARKER

    def test_service_refuses_to_clear_hidden_boe(self):
        with self.assertRaises(ValidationError):
            update_invoice_no(self.boe, "")

    def test_same_value_is_a_noop_not_an_error(self):
        update_invoice_no(self.boe, OTH_INVOICE_MARKER)

    def test_restored_boe_can_be_edited_again(self):
        restore_boe(self.boe, user=self.user)
        self.boe.refresh_from_db()
        update_invoice_no(self.boe, "NEW-1")
        assert BillOfEntryModel.objects.get(pk=self.boe.pk).invoice_no == "NEW-1"

    def test_direct_api_patch_and_update_invoice_no_cannot_unhide(self):
        from django.urls import reverse
        self.user.is_superuser = self.user.is_staff = True
        self.user.save()
        c = APIClient(); c.force_authenticate(self.user)
        detail = reverse("bill_of_entry:bill-of-entries-detail", args=[self.boe.pk])
        assert c.patch(detail, {"invoice_no": "X-1"}, format="json").status_code == 400
        assert c.post(detail + "update-invoice-no/", {"invoice_no": "X-1"}, format="json").status_code == 400
        self.boe.refresh_from_db()
        assert self.boe.invoice_no == OTH_INVOICE_MARKER
