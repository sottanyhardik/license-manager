import pytest
from apps.license.tasks import update_all_license_balances
@pytest.mark.django_db
def test_task_runs_empty():
    r = update_all_license_balances.apply(args=["all"]).get()
    assert r["status"] == "success"
