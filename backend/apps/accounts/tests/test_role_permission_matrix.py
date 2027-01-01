"""Role x endpoint access matrix.

Expected access is the rule table below (taken from the permission classes and the
frontend `authorizationRoles.ts`), not read back from the code under test.
Writes use an empty body and DELETE targets a non-existent id, so an allowed role
gets 400/404 and a forbidden one 403: the matrix can never create or remove data.
"""
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

User = get_user_model()
DENIED = (401, 403)

ALL_ROLES = [
    "LICENSE_MANAGER", "LICENSE_VIEWER", "ALLOTMENT_MANAGER", "ALLOTMENT_VIEWER",
    "BOE_MANAGER", "BOE_VIEWER", "TL_GENERATE", "ACCOUNT_ACCESS",
    "TRADE_MANAGER", "TRADE_VIEWER", "INCENTIVE_LICENSE_MANAGER", "INCENTIVE_LICENSE_VIEWER",
    "REPORT_VIEWER", "LEDGER_MANAGER", "USER_MANAGER",
]
REPORT_READERS = {"REPORT_VIEWER", "LICENSE_MANAGER", "TRADE_MANAGER", "ALLOTMENT_MANAGER", "BOE_MANAGER", "INCENTIVE_LICENSE_MANAGER"}
RECON_READ = {"TRADE_MANAGER", "TRADE_VIEWER", "BOE_MANAGER", "BOE_VIEWER", "ACCOUNT_ACCESS", "TL_GENERATE"}

# path -> (roles allowed to read, roles allowed to write; empty set = nobody but superuser)
RULES = {
    "licenses/": ({"LICENSE_MANAGER", "LICENSE_VIEWER", "TRADE_VIEWER", "TRADE_MANAGER"}, {"LICENSE_MANAGER"}),
    "license-item-plans/": ({"LICENSE_MANAGER", "LICENSE_VIEWER", "TRADE_VIEWER", "TRADE_MANAGER"}, None),  # direct POST is disabled by design (business 403)
    "license-item-plans/bulk-upsert/": ({"LICENSE_MANAGER", "LICENSE_VIEWER", "TRADE_VIEWER", "TRADE_MANAGER"}, {"LICENSE_MANAGER"}),
    "sion-planning-rules/": ({"LICENSE_MANAGER", "LICENSE_VIEWER", "TRADE_VIEWER", "TRADE_MANAGER"}, {"LICENSE_MANAGER"}),
    "allotments/": ({"ALLOTMENT_MANAGER", "ALLOTMENT_VIEWER"}, {"ALLOTMENT_MANAGER"}),
    "bill-of-entries/": ({"BOE_MANAGER", "BOE_VIEWER", "ACCOUNT_ACCESS", "TL_GENERATE"}, {"BOE_MANAGER"}),
    "trades/": ({"TRADE_MANAGER", "TRADE_VIEWER"}, {"TRADE_MANAGER"}),
    "payments/": ({"TRADE_MANAGER", "TRADE_VIEWER"}, {"TRADE_MANAGER"}),
    "incentive-licenses/": ({"INCENTIVE_LICENSE_MANAGER", "INCENTIVE_LICENSE_VIEWER"}, {"INCENTIVE_LICENSE_MANAGER"}),
    "auth/users/": ({"USER_MANAGER"}, {"USER_MANAGER"}),
    "mds/status/": ({"USER_MANAGER"}, {"USER_MANAGER"}),
    "reports/active-licenses/": (REPORT_READERS, set()),
    "reports/expiring-licenses/": (REPORT_READERS, set()),
    "reports/item-pivot/": (REPORT_READERS, set()),
    "reports/item-report/": (REPORT_READERS, set()),
    "reports/planned-report/": (REPORT_READERS, set()),
    "reports/license-purchase-profit/": (REPORT_READERS, set()),
    "licenses/active-dfia-report/": (REPORT_READERS, set()),
    "inventory-balance/": (REPORT_READERS, set()),
    "license-ledger/": ({"TRADE_VIEWER", "TRADE_MANAGER", "LICENSE_MANAGER", "LEDGER_MANAGER"}, None),
    "reconciliation/audit-log/": (RECON_READ, None),
}

# Real CRUD collections: DELETE <path>999999/ routes to a detail view, so permissions (not routing) decide the answer.
DELETE_PATHS = {"licenses/", "allotments/", "bill-of-entries/", "trades/", "payments/", "incentive-licenses/", "auth/users/"}


def _user(name, roles, **kw):
    u = User.objects.create_user(username=name, email=f"{name}@example.invalid", password="Matrix#Pass12345", **kw)
    for r in roles:
        u.groups.add(Group.objects.get_or_create(name=r)[0])
    return u


def _client(user=None):
    c = APIClient()
    if user:
        c.force_authenticate(user)
    return c


def _allowed(status):
    return status not in DENIED


@pytest.fixture
def role_users(db):
    return {r: _user(f"role_{r.lower()}", [r]) for r in ALL_ROLES}


@pytest.mark.django_db
@pytest.mark.parametrize("path", sorted(RULES))
def test_read_matrix(path, role_users):
    read_roles, _ = RULES[path]
    wrong = []
    for role, user in role_users.items():
        got = _client(user).get(f"/api/{path}")
        if _allowed(got.status_code) != (role in read_roles):
            wrong.append(f"{role}: GET {path} -> {got.status_code}, expected {'allowed' if role in read_roles else 'denied'}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.django_db
@pytest.mark.parametrize("path", sorted(p for p, (_, w) in RULES.items() if w is not None))
def test_write_matrix(path, role_users):
    _, write_roles = RULES[path]
    wrong = []
    for role, user in role_users.items():
        c = _client(user)
        calls = [("POST", c.post(f"/api/{path}", {}, format="json"))]
        if path in DELETE_PATHS:
            calls.append(("DELETE", c.delete(f"/api/{path}999999/")))
        for label, resp in calls:
            if _allowed(resp.status_code) != (role in write_roles):
                wrong.append(f"{role}: {label} {path} -> {resp.status_code}, expected {'allowed' if role in write_roles else 'denied'}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.django_db
def test_reconciliation_write_needs_both_trade_and_boe_manager():
    cases = {
        "none": ([], False), "trade_only": (["TRADE_MANAGER"], False), "boe_only": (["BOE_MANAGER"], False),
        "viewers_only": (["TRADE_VIEWER", "BOE_VIEWER"], False), "both": (["TRADE_MANAGER", "BOE_MANAGER"], True),
    }
    wrong = []
    for name, (roles, ok) in cases.items():
        r = _client(_user(f"recon_{name}", roles)).post("/api/reconciliation/note/", {}, format="json")
        if _allowed(r.status_code) != ok:
            wrong.append(f"{name}: POST reconciliation/note -> {r.status_code}, expected {'allowed' if ok else 'denied'}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.django_db
@pytest.mark.parametrize("path", sorted(RULES))
def test_anonymous_is_always_denied(path):
    assert _client().get(f"/api/{path}").status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("path", sorted(RULES))
def test_staff_flag_and_no_roles_grant_nothing(path):
    """is_staff without a role (and without is_superuser) must not open any module."""
    wrong = []
    for name, kw in (("staff_noroles", {"is_staff": True}), ("plain_noroles", {})):
        r = _client(_user(name, [], **kw)).get(f"/api/{path}")
        if _allowed(r.status_code):
            wrong.append(f"{name}: GET {path} -> {r.status_code}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.django_db
def test_superuser_passes_every_module_gate():
    su = _user("su_matrix", [], is_superuser=True, is_staff=True)
    wrong = [f"{p} -> {s}" for p in RULES if (s := _client(su).get(f"/api/{p}").status_code) in DENIED]
    assert not wrong, "\n".join(wrong)


# --------------------------------------------------------------------------------------
# Privilege-escalation checks
# --------------------------------------------------------------------------------------
@pytest.fixture
def manager(db):
    return _user("um_manager", ["USER_MANAGER"])


@pytest.mark.django_db
def test_user_manager_cannot_see_or_touch_superuser_or_staff(manager):
    su = _user("target_su", [], is_superuser=True, is_staff=True)
    staff = _user("target_staff", [], is_staff=True)
    c = _client(manager)
    ids = {u["id"] for u in (c.get("/api/auth/users/").json().get("results") or c.get("/api/auth/users/").json())}
    assert su.pk not in ids and staff.pk not in ids
    wrong = []
    for target in (su, staff):
        for label, resp in (
            ("GET", c.get(f"/api/auth/users/{target.pk}/")),
            ("PATCH", c.patch(f"/api/auth/users/{target.pk}/", {"is_active": False}, format="json")),
            ("DELETE", c.delete(f"/api/auth/users/{target.pk}/")),
            ("reset-password", c.post(f"/api/auth/users/{target.pk}/reset-password/", {"password": "N3w#Passw0rd!x"}, format="json")),
        ):
            if resp.status_code != 404:
                wrong.append(f"{label} {target.username} -> {resp.status_code}")
    assert not wrong, "\n".join(wrong)
    su.refresh_from_db(); staff.refresh_from_db()
    assert su.is_active and staff.is_active and su.check_password("Matrix#Pass12345") and staff.check_password("Matrix#Pass12345")


@pytest.mark.django_db
def test_user_manager_cannot_create_a_superuser_or_staff(manager):
    c = _client(manager)
    r = c.post("/api/auth/users/", {"username": "minted", "email": "minted@example.invalid", "password": "Str0ng#Passw0rd!", "is_superuser": True, "is_staff": True, "roles": ["LICENSE_VIEWER"]}, format="json")
    u = User.objects.filter(username="minted").first()
    assert u is None or (not u.is_superuser and not u.is_staff), f"USER_MANAGER minted privileged user (status {r.status_code})"


@pytest.mark.django_db
def test_user_manager_cannot_promote_self_to_superuser(manager):
    _client(manager).patch(f"/api/auth/users/{manager.pk}/", {"is_superuser": True, "is_staff": True}, format="json")
    manager.refresh_from_db()
    assert not manager.is_superuser and not manager.is_staff


@pytest.mark.django_db
def test_self_service_profile_cannot_change_privileges():
    u = _user("selfsvc", ["LICENSE_VIEWER"])
    c = _client(u)
    for method in (c.patch, c.put):
        method("/api/auth/me/", {"is_superuser": True, "is_staff": True, "roles": ["USER_MANAGER"], "groups": [1], "first_name": "ok", "username": "selfsvc"}, format="json")
    u.refresh_from_db()
    assert not u.is_superuser and not u.is_staff
    assert u.get_role_codes() == ["LICENSE_VIEWER"]


@pytest.mark.django_db
def test_role_less_user_gets_no_module_data_from_authenticated_only_endpoints():
    """Endpoints guarded only by IsAuthenticated must not leak business data to a user with no role."""
    c = _client(_user("noroles_dash", []))
    leaks = []
    for path in ("dashboard/", "import-item-suggestion/", "tasks/"):
        r = c.get(f"/api/{path}")
        body = r.content[:300].decode("utf8", "replace")
        print("AUTH_ONLY", path, r.status_code, body[:160])
        if r.status_code == 200 and len(r.content) > 200:
            leaks.append(f"{path} -> 200, {len(r.content)} bytes")
    assert not leaks, "\n".join(leaks)


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["masters/throttle-reset/", "masters/throttle-stats/", "masters/throttle-health/"])
def test_throttle_admin_endpoints_deny_role_users_including_user_manager(path, manager):
    for name, user in (("user_manager", manager), ("license_manager", _user("lm_thr", ["LICENSE_MANAGER"]))):
        r = _client(user).get(f"/api/{path}")
        assert r.status_code in DENIED, f"{name}: GET {path} -> {r.status_code}"


@pytest.mark.django_db
def test_master_data_writes_follow_roles():
    """Master data (companies, ports, HS codes, ...) writes: record who is allowed, assert viewers/outsiders are not."""
    wrong = []
    for entity in ("companies", "ports", "hs-codes", "sion-classes", "exchange-rates", "item-names"):
        for role in ("LICENSE_VIEWER", "ALLOTMENT_VIEWER", "BOE_VIEWER", "TRADE_VIEWER", "REPORT_VIEWER"):
            r = _client(_user(f"mst_{entity}_{role}".lower()[:30], [role])).post(f"/api/masters/{entity}/", {}, format="json")
            if r.status_code not in DENIED:
                wrong.append(f"{role}: POST masters/{entity}/ -> {r.status_code}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.django_db
def test_deactivated_user_token_stops_working():
    u = _user("deact", ["LICENSE_VIEWER"])
    from rest_framework_simplejwt.tokens import RefreshToken
    access = str(RefreshToken.for_user(u).access_token)
    c = APIClient(); c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert c.get("/api/licenses/").status_code == 200
    u.is_active = False; u.save()
    assert c.get("/api/licenses/").status_code in DENIED


@pytest.mark.django_db
def test_removing_a_role_takes_effect_immediately_on_an_existing_token():
    u = _user("revoked_role", ["LICENSE_VIEWER"])
    from rest_framework_simplejwt.tokens import RefreshToken
    c = APIClient(); c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(u).access_token}")
    assert c.get("/api/licenses/").status_code not in DENIED
    u.groups.clear()
    assert c.get("/api/licenses/").status_code in DENIED


@pytest.mark.django_db
def test_company_sensitive_fields_visible_only_to_finance_roles():
    from apps.core.models import CompanyModel
    CompanyModel.objects.create(name="Mask Co", iec="9900000001", pan="ABCDE1234F", gst_number="27ABCDE1234F1Z5",
                                bank_account_number="000111222333", bank_name="Test Bank", ifsc_code="TEST0000001")
    sensitive = {"pan", "gst_number", "bank_account_number", "bank_name", "ifsc_code", "account_type"}
    full = {"USER_MANAGER", "LICENSE_MANAGER", "TRADE_MANAGER", "BOE_MANAGER", "ACCOUNT_ACCESS"}
    wrong = []
    for role in ("USER_MANAGER", "LICENSE_MANAGER", "TRADE_MANAGER", "BOE_MANAGER", "ACCOUNT_ACCESS",
                 "LICENSE_VIEWER", "TRADE_VIEWER", "BOE_VIEWER", "ALLOTMENT_VIEWER", "REPORT_VIEWER", "TL_GENERATE"):
        r = _client(_user(f"co_{role.lower()}", [role])).get("/api/masters/companies/")
        assert r.status_code == 200, f"{role}: {r.status_code}"
        rows = r.json().get("results", r.json())
        row = next(x for x in rows if x["name"] == "Mask Co")
        present = sensitive & set(row)
        if (role in full) != bool(present):
            wrong.append(f"{role}: sensitive fields present={sorted(present)}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.django_db
def test_user_manager_cannot_assign_an_unknown_role_silently(manager):
    """An unknown role code must be rejected, not dropped: otherwise 'create user with LICENSE_MANAGER' can yield a role-less user."""
    r = _client(manager).post("/api/auth/users/", {"username": "ghostrole", "email": "g@example.invalid", "password": "Str0ng#Passw0rd!", "roles": ["NOT_A_REAL_ROLE"]}, format="json")
    assert r.status_code >= 400, f"accepted with {r.status_code}; roles={User.objects.get(username='ghostrole').get_role_codes()}"
