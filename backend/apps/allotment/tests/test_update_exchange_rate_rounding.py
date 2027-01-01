"""Owner decision 2027-01-01: money is HALF_UP 2dp. The command used the context default (HALF_EVEN): 0.125 -> 0.12."""
from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.allotment.models import AllotmentModel
from apps.core.models import CompanyModel

pytestmark = pytest.mark.django_db


def test_update_exchange_rate_rounds_half_up():
    company = CompanyModel.objects.create(iec="1234500001", name="Round Co")
    a = AllotmentModel.objects.create(company=company, cif_fc=Decimal("1.25"))
    call_command("update_exchange_rate", "--exchange-rate", "0.1")
    a.refresh_from_db()
    assert a.cif_inr == Decimal("0.13")   # 1.25 * 0.1 = 0.125 -> HALF_UP
