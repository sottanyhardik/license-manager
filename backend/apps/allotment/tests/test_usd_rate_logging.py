import logging
from unittest import mock

import pytest


@pytest.mark.django_db
def test_rate_lookup_failure_is_logged_and_returns_none(caplog):
    from apps.allotment.api.views import _get_active_usd_rate

    with mock.patch("apps.core.models.ExchangeRateModel.objects") as objs, caplog.at_level(logging.ERROR):
        objs.order_by.side_effect = RuntimeError("db down")
        assert _get_active_usd_rate() is None
    assert "USD rate lookup failed" in caplog.text
