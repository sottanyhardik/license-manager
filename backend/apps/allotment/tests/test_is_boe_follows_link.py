"""Increment 14 (owner decision 2027-01-01): AllotmentModel.is_boe follows the BOE link."""
import importlib

import pytest
from django.apps import apps as django_apps
from django.utils import timezone

from apps.allotment.models import AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel
from apps.core.models import CompanyModel

pytestmark = pytest.mark.django_db


def _boe(n):
    return BillOfEntryModel.objects.create(bill_of_entry_number=f"9{n:08d}", bill_of_entry_date=timezone.now().date())


@pytest.fixture
def allot():
    company = CompanyModel.objects.create(iec="5550001111", name="IsBoe Co")
    return AllotmentModel.objects.create(company=company)


def flag(a):
    return AllotmentModel.objects.values_list("is_boe", flat=True).get(pk=a.pk)


def test_forward_add_remove_and_clear(allot):
    b1, b2 = _boe(1), _boe(2)
    assert flag(allot) is False
    b1.allotment.add(allot)
    assert flag(allot) is True
    b2.allotment.add(allot)
    b1.allotment.remove(allot)
    assert flag(allot) is True            # still linked through b2
    b2.allotment.clear()
    assert flag(allot) is False


def test_forward_set_replaces_links(allot):
    b1 = _boe(3)
    b1.allotment.set([allot])
    assert flag(allot) is True
    b1.allotment.set([])
    assert flag(allot) is False


def test_reverse_side_add_remove_clear(allot):
    b1 = _boe(4)
    allot.bill_of_entry.add(b1)
    assert flag(allot) is True
    allot.bill_of_entry.remove(b1)
    assert flag(allot) is False
    allot.bill_of_entry.add(b1)
    allot.bill_of_entry.clear()
    assert flag(allot) is False


def test_sync_does_not_touch_modified_on(allot):
    before = AllotmentModel.objects.values_list("modified_on", flat=True).get(pk=allot.pk)
    _boe(5).allotment.add(allot)
    assert AllotmentModel.objects.values_list("modified_on", flat=True).get(pk=allot.pk) == before


def test_migration_aligns_stale_flags_in_both_directions(allot):
    company = allot.company
    stale_false = AllotmentModel.objects.create(company=company)        # linked but flag False
    stale_true = AllotmentModel.objects.create(company=company, is_boe=True)  # flag True but no link
    ok = AllotmentModel.objects.create(company=company)
    _boe(6).allotment.add(ok)
    # Reproduce the drift the signal now prevents (as in the reviewed snapshot): queryset update bypasses signals.
    b = _boe(7)
    b.allotment.add(stale_false)
    AllotmentModel.objects.filter(pk=stale_false.pk).update(is_boe=False)
    assert flag(stale_false) is False and flag(stale_true) is True

    mod = importlib.import_module("apps.allotment.migrations.0016_is_boe_follows_boe_link")
    mod.align_is_boe(django_apps, None)

    assert flag(stale_false) is True
    assert flag(stale_true) is False
    assert flag(ok) is True
    assert flag(allot) is False


def test_deleting_the_boe_clears_the_flag_unless_another_link_remains(allot):
    """Deleting a BOE removes its link rows without an m2m_changed signal; the flag must still follow."""
    b1, b2 = _boe(3), _boe(4)
    b1.allotment.add(allot)
    b2.allotment.add(allot)
    b1.delete()
    assert flag(allot) is True            # still linked through b2
    b2.delete()
    assert flag(allot) is False


def test_queryset_delete_of_boes_clears_the_flag(allot):
    b = _boe(5)
    b.allotment.add(allot)
    BillOfEntryModel.objects.filter(pk=b.pk).delete()
    assert flag(allot) is False


def test_merge_keeps_the_flag_because_the_link_moves_to_the_target(allot):
    """merge_boe adds the source's allotments to the target, then deletes the source: flag must stay True."""
    from apps.bill_of_entry.services.boe_service import merge_boe

    source, target = _boe(6), _boe(7)
    source.allotment.add(allot)
    assert flag(allot) is True
    merge_boe(target, source.pk)
    assert not BillOfEntryModel.objects.filter(pk=source.pk).exists()
    assert list(target.allotment.values_list("pk", flat=True)) == [allot.pk]
    assert flag(allot) is True


def test_reverse_side_add_and_set_empty(allot):
    """The allotment side of the relation (`allotment.bill_of_entry`) must keep the flag in step too."""
    b = _boe(8)
    allot.bill_of_entry.add(b)
    assert flag(allot) is True
    allot.bill_of_entry.set([])
    assert flag(allot) is False


def test_bulk_delete_of_boes_sharing_one_allotment_clears_the_flag(allot):
    b1, b2, b3 = _boe(9), _boe(10), _boe(11)
    for b in (b1, b2, b3):
        b.allotment.add(allot)
    BillOfEntryModel.objects.filter(pk__in=[b1.pk, b2.pk, b3.pk]).delete()
    assert flag(allot) is False


@pytest.mark.django_db(transaction=True)
def test_rolled_back_boe_delete_keeps_the_flag(allot):
    from django.db import transaction

    b = _boe(12)
    pk = b.pk  # delete() clears the instance pk
    b.allotment.add(allot)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            b.delete()
            raise RuntimeError("abort")
    assert BillOfEntryModel.objects.filter(pk=pk).exists()
    assert flag(allot) is True


def test_boe_destroy_endpoint_clears_the_flag(allot):
    """The real DELETE endpoint (perform_destroy with its row locks) goes through the same signals."""
    from django.urls import reverse
    from rest_framework.test import APIClient

    from apps.accounts.models import User

    user = User.objects.create_superuser(username="isboe-admin", email="isboe@example.com", password="RoleP@ssw0rd123")
    client = APIClient()
    client.force_authenticate(user)
    b = _boe(13)
    b.allotment.add(allot)
    assert flag(allot) is True
    resp = client.delete(reverse("bill_of_entry:bill-of-entries-detail", args=[b.pk]))
    assert resp.status_code in (200, 204), resp.content
    assert not BillOfEntryModel.objects.filter(pk=b.pk).exists()
    assert flag(allot) is False
