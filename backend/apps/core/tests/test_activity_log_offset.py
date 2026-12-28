import pytest
from rest_framework.test import APIClient

from apps.core.models import ActivityLog

URL = "/api/masters/activity-logs/"


@pytest.mark.django_db
def test_offset_pages_past_limit_and_keeps_bare_list():
    from apps.accounts.models import User

    user = User.objects.create_user(username="al_admin", email="a@example.com", password="x", is_superuser=True, is_staff=True)
    for i in range(5):
        ActivityLog.objects.create(username=f"u{i}", action="VIEW", module="m", endpoint="/x/", method="GET", status_code=200)
    c = APIClient()
    c.force_authenticate(user)

    first = c.get(URL, {"limit": 2}).data
    second = c.get(URL, {"limit": 2, "offset": 2}).data
    assert isinstance(first, list) and len(first) == 2 and len(second) == 2
    assert not {r["id"] for r in first} & {r["id"] for r in second}
    assert len(c.get(URL, {"limit": 2, "offset": "junk"}).data) == 2
    assert len(c.get(URL, {"limit": 2, "offset": -5}).data) == 2
