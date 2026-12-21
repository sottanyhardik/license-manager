"""Development-only Import Item registry stats: works in development, 404 in production, never writes."""
import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APIClient

URL = "/api/item-pivot/matching/item-name-mapping/import/dictionary-stats/"


@pytest.fixture
def client(db):
    c = APIClient()
    c.force_authenticate(get_user_model().objects.create_superuser("dict-admin", "d@example.com", "x"))
    return c


@override_settings(IS_PRODUCTION=False)
def test_stats_available_in_development(client):
    data = client.get(URL).json()
    assert set(data) == {"confirmed_mappings", "manual_applied", "auto_reused", "conflicts",
                         "unmatched_records", "unmatched_descriptions"}


@override_settings(IS_PRODUCTION=True)
def test_stats_blocked_in_production(client):
    assert client.get(URL).status_code == 404
