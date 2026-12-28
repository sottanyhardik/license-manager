import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_generates_id_when_absent():
    rid = APIClient().get("/api/auth/login/").headers["X-Request-ID"]
    assert len(rid) == 32


@pytest.mark.django_db
def test_reuses_clean_inbound_id():
    assert APIClient().get("/api/auth/login/", HTTP_X_REQUEST_ID="abc-123.x").headers["X-Request-ID"] == "abc-123.x"


@pytest.mark.django_db
@pytest.mark.parametrize("bad", ["a b", "x" * 65, "id;<script>"])
def test_replaces_unsafe_inbound_id(bad):
    rid = APIClient().get("/api/auth/login/", HTTP_X_REQUEST_ID=bad).headers["X-Request-ID"]
    assert rid != bad and len(rid) == 32
