"""A failed balance refresh on an import item must be logged, not swallowed."""
import logging
from types import SimpleNamespace
from unittest.mock import patch

from apps.license.models.core import update_balance


def test_balance_refresh_failure_is_logged(caplog):
    instance = SimpleNamespace(pk=42)
    with patch("apps.core.scripts.calculate_balance.update_balance_values", side_effect=RuntimeError("boom")), \
            patch("apps.license.models.core.transaction.on_commit", side_effect=lambda fn: fn()), \
            patch("backend.setup.migrations_script.filter_list", return_value=[]), \
            caplog.at_level(logging.ERROR):
        update_balance(sender=None, instance=instance)

    assert any("update_balance_values failed for import item 42" in r.getMessage() for r in caplog.records)
