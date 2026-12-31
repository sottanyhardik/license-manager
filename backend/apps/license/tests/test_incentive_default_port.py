"""DEF-008: the incentive-licence form default port is resolved by code, never a hardcoded pk."""
import pytest
from rest_framework.test import APIClient

from apps.core.models import PortModel

URL = "/api/incentive-licenses/"


def _field_meta(client):
    """field_meta as the form receives it: from the list response and from OPTIONS."""
    listed = client.get(URL).data["field_meta"]
    options = client.options(URL).data["field_meta"]
    return listed, options


@pytest.fixture
def client(admin_user):
    c = APIClient()
    c.force_authenticate(admin_user)
    return c


@pytest.mark.django_db
def test_default_port_is_the_port_with_code_innsa1_whatever_its_pk(client):
    PortModel.objects.create(code="OTHER1", name="Other")
    port = PortModel.objects.create(code="INNSA1", name="NHAVA SHEVA SEA")
    assert port.pk != 513
    for meta in _field_meta(client):
        assert meta["port_code"]["default"] == port.pk


@pytest.mark.django_db
def test_no_default_when_the_port_does_not_exist(client):
    PortModel.objects.create(code="OTHER1", name="Other")
    for meta in _field_meta(client):
        assert "default" not in meta["port_code"]


@pytest.mark.django_db
def test_a_port_that_happens_to_have_pk_513_is_not_special(client):
    PortModel.objects.create(pk=513, code="ZZOTHER", name="Not the default")
    for meta in _field_meta(client):
        assert "default" not in meta["port_code"]


@pytest.mark.django_db
def test_other_field_meta_is_unchanged(client):
    PortModel.objects.create(code="INNSA1", name="NHAVA SHEVA SEA")
    meta, _ = _field_meta(client)
    assert meta["is_active"]["default"] is True
    assert meta["port_code"]["fk_endpoint"] == "/api/masters/ports/"
    assert meta["license_type"]["required"] is True
