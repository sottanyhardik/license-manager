"""OD-07 part 1: additive /api/v1/ aliases mirror the legacy /api/ surface exactly."""
import pytest
from django.test import override_settings
from django.urls import reverse, resolve

SUFFIXES = [
    "health/",
    "auth/me/",
    "licenses/",
    "allotments/",
    "bill-of-entries/",
    "trades/",
    "reconciliation/summary/",
    "masters/companies/",
    "sync/status/",
    "mds/status/",
    "does-not-exist/",
]


def _body(resp):
    try:
        return resp.json()
    except Exception:
        return resp.content


@pytest.mark.django_db
@pytest.mark.parametrize("suffix", SUFFIXES)
def test_authenticated_v1_matches_legacy(authenticated_client, suffix):
    legacy = authenticated_client.get(f"/api/{suffix}")
    v1 = authenticated_client.get(f"/api/v1/{suffix}")
    assert v1.status_code == legacy.status_code
    if suffix == "does-not-exist/":
        assert legacy.status_code == 404
    assert _body(v1) == _body(legacy)


@pytest.mark.django_db
@pytest.mark.parametrize("suffix", SUFFIXES)
def test_anonymous_rejected_identically(api_client, suffix):
    legacy = api_client.get(f"/api/{suffix}")
    v1 = api_client.get(f"/api/v1/{suffix}")
    assert v1.status_code == legacy.status_code
    assert _body(v1) == _body(legacy)


@pytest.mark.django_db
def test_protected_endpoints_deny_anonymous(api_client):
    for suffix in ("licenses/", "trades/", "auth/me/"):
        assert api_client.get(f"/api/v1/{suffix}").status_code in (401, 403)


@pytest.mark.parametrize(
    "name,legacy_path",
    [
        ("api-health", "/api/health/"),
        ("mds-status", "/api/mds/status/"),
        ("accounts:api-me", "/api/auth/me/"),
        ("accounts:api-login", "/api/auth/login/"),
        ("license:licenses-list", "/api/licenses/"),
        ("allotment:allotment-list", "/api/allotments/"),
        ("bill_of_entry:bill-of-entries-list", "/api/bill-of-entries/"),
        ("trade:trade-list", "/api/trades/"),
        ("reconciliation:reconciliation-summary", "/api/reconciliation/summary/"),
        ("masters:companymodel-list", "/api/masters/companies/"),
        ("sync:sync-status", "/api/sync/status/"),
    ],
)
def test_reverse_still_returns_legacy_path(name, legacy_path):
    assert reverse(name) == legacy_path
    assert resolve(legacy_path).view_name == name


def test_v1_names_are_namespaced_and_legacy_is_default_instance():
    assert reverse("v1:v1-license:licenses-list") == "/api/v1/licenses/"
    assert reverse("v1:api-health") == "/api/v1/health/"
    for suffix in SUFFIXES[:-1]:
        a, b = resolve(f"/api/{suffix}"), resolve(f"/api/v1/{suffix}")
        assert getattr(a.func, "cls", a.func) is getattr(b.func, "cls", b.func)
        assert b.view_name.startswith("v1:")
        assert not a.view_name.startswith("v1:")


def test_schema_documents_legacy_only():
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator(urlconf="lmanagement.urls_schema").get_schema(request=None, public=True)
    assert schema["paths"]
    for known in ("/api/licenses/", "/api/bill-of-entries/", "/api/trades/", "/api/auth/me/"):
        assert known in schema["paths"], known
    assert not any(p.startswith("/api/v1/") for p in schema["paths"])


@pytest.mark.django_db
def test_media_alias_parity(tmp_path, api_client, django_user_model):
    (tmp_path / "misc").mkdir()
    (tmp_path / "misc" / "ok.txt").write_bytes(b"hello")
    (tmp_path / "licenses").mkdir()
    (tmp_path / "licenses" / "orphan.pdf").write_bytes(b"x")  # no owning row -> superuser only
    plain = django_user_model.objects.create_user(username="plain", password="x-pass-123!")
    with override_settings(MEDIA_ROOT=tmp_path, MEDIA_X_ACCEL_REDIRECT=""):
        api_client.force_authenticate(plain)
        for rel, expected in (("misc/ok.txt", 200), ("licenses/orphan.pdf", 404), ("misc/missing.txt", 404)):
            legacy = api_client.get(f"/api/media/{rel}")
            v1 = api_client.get(f"/api/v1/media/{rel}")
            assert legacy.status_code == v1.status_code == expected, rel
            if expected == 200:
                assert b"".join(legacy.streaming_content) == b"".join(v1.streaming_content) == b"hello"
        # anonymous denied identically
        api_client.force_authenticate(None)
        a, b = api_client.get("/api/media/misc/ok.txt"), api_client.get("/api/v1/media/misc/ok.txt")
        assert a.status_code == b.status_code in (401, 403)
        # empty media path -> JSON 404 on both
        api_client.force_authenticate(plain)
        for url in ("/api/media/", "/api/v1/media/"):
            r = api_client.get(url)
            assert r.status_code == 404 and r.json() == {"detail": "Not found."}


def test_activity_log_module_ignores_v1_segment():
    from apps.core.middleware import _infer_module

    assert _infer_module("/api/licenses/12/") == "licenses"
    assert _infer_module("/api/v1/licenses/12/") == "licenses"
    assert _infer_module("/api/v1/auth/me/") == "auth"
    assert _infer_module("/api/v1/") == "v1"
