from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied

from apps.core.models import CompanyModel, PortModel
from apps.incentives import services
from apps.incentives.models import ScripLedgerEntry as E
from apps.license.models import IncentiveLicense

D = date(2025, 1, 1)


@pytest.fixture
def scrip(db):
    c = CompanyModel.objects.create(name="Exp", iec="EXP1")
    p = PortModel.objects.create(code="INMAA1", name="Chennai")
    return IncentiveLicense.objects.create(
        license_type="RODTEP", license_number="S1", license_date=D, exporter=c, port_code=p)


def test_balance_is_sum_and_decimal(scrip):
    services.post(scrip, E.ISSUE, "100.10", D, "k1")
    services.post(scrip, E.UTILISATION, "40.05", D, "k2")
    assert services.balance(scrip.pk) == Decimal("60.05")


def test_idempotent_retry(scrip):
    a = services.post(scrip, E.ISSUE, "10", D, "k1")
    assert services.post(scrip, E.ISSUE, "10", D, "k1").pk == a.pk
    assert services.balance(scrip.pk) == Decimal("10")


def test_overdraw_rejected(scrip):
    services.post(scrip, E.ISSUE, "10", D, "k1")
    with pytest.raises(ValueError):
        services.post(scrip, E.UTILISATION, "10.01", D, "k2")


def test_immutable(scrip):
    e = services.post(scrip, E.ISSUE, "10", D, "k1")
    e.note = "x"
    with pytest.raises(PermissionDenied):
        e.save()
    with pytest.raises(PermissionDenied):
        e.delete()


def test_reverse_once(scrip):
    e = services.post(scrip, E.ISSUE, "10", D, "k1")
    services.reverse(e, "r1", D)
    assert services.balance(scrip.pk) == Decimal("0")
    with pytest.raises(ValueError):
        services.reverse(e, "r2", D)


def test_sync_tracks_license_value_and_sales(scrip):
    scrip.license_value = Decimal("1000.00")
    scrip.save()
    assert services.balance(scrip.pk) == scrip.balance_value == Decimal("1000.00")
    scrip.license_value = Decimal("900.00")
    scrip.save()
    assert services.drift(scrip) == 0 and services.balance(scrip.pk) == Decimal("900.00")
    assert E.objects.filter(scrip=scrip).count() == 2  # ISSUE + one ADJUSTMENT, history kept


def test_sale_line_posts_transfer_out_and_removal_restores(scrip):
    from apps.trade.models import LicenseTrade, IncentiveTradeLine
    scrip.license_value = Decimal("1000.00")
    scrip.save()
    t = LicenseTrade.objects.create(
        from_company=scrip.exporter, to_company=CompanyModel.objects.create(name="Buyer", iec="BUYER1"), direction="SALE",
        invoice_number="I1", invoice_date=D, license_type="INCENTIVE")
    tl = IncentiveTradeLine.objects.create(trade=t, incentive_license=scrip, license_value=Decimal("300.00"))
    scrip.refresh_from_db()
    assert scrip.balance_value == services.balance(scrip.pk) == Decimal("700.00")
    tl.delete()
    scrip.refresh_from_db()
    assert scrip.balance_value == services.balance(scrip.pk) == Decimal("1000.00")


def test_seis_is_a_valid_incentive_type(scrip):
    scrip.license_type = "SEIS"
    scrip.full_clean()


@pytest.mark.django_db
def test_ledger_endpoint_read_only_balance_and_drift(scrip, django_user_model):
    # save() syncs ISSUE=license_value(1000); post a utilisation to create drift
    scrip.license_value = Decimal('1000.00')
    scrip.save()
    from rest_framework.test import APIClient
    from django.contrib.auth.models import Group
    user = django_user_model.objects.create_user(username='incviewer', password='x')
    g, _ = Group.objects.get_or_create(name='INCENTIVE_LICENSE_VIEWER')
    user.groups.add(g)
    client = APIClient()
    client.force_authenticate(user)
    services.post(scrip, E.UTILISATION, '40.00', scrip.license_date, 'k2')
    res = client.get(f'/api/incentive-licenses/{scrip.pk}/ledger/')
    assert res.status_code == 200
    assert res.data['ledger_balance'] == '960.00'
    assert res.data['stored_balance_value'] == '1000.00'
    assert res.data['drift'] == '-40.00'
    assert res.data['entry_count'] == 2
    assert res.data['entries'][1]['entry_type'] == 'UTILISATION'


@pytest.mark.django_db
def test_ledger_endpoint_requires_role(scrip, django_user_model):
    from rest_framework.test import APIClient
    user = django_user_model.objects.create_user(username='norole', password='x')
    client = APIClient()
    client.force_authenticate(user)
    res = client.get(f'/api/incentive-licenses/{scrip.pk}/ledger/')
    assert res.status_code == 403
