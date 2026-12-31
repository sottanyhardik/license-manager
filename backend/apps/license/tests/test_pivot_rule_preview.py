"""Preview of which DFIAs a pivot rule change would move. Nothing is written."""
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.constants import GE
from apps.core.models import CompanyModel, HeadSIONNormsModel, HSCodeModel, PurchaseStatus, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, PivotCategoryRule
from apps.license.services.product_classification import classify_product

pytestmark = pytest.mark.django_db
URL = "license:pivot-category-rules-preview"


@pytest.fixture
def dfias():
    company = CompanyModel.objects.create(iec=f"98{uuid.uuid4().int % 10**8:08d}", name="Preview Exporter")
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    head = HeadSIONNormsModel.objects.create(name=f"PV{uuid.uuid4().hex[:6]}")
    norms = {n: SionNormClassModel.objects.create(head_norm=head, norm_class=n, is_active=True) for n in ("E5", "A3627")}

    def licence(number, norm, hsn, description, expires_in=30):
        lic = LicenseDetailsModel.objects.create(
            license_number=number, license_date=date.today() - timedelta(days=200),
            license_expiry_date=date.today() + timedelta(days=expires_in), exporter=company, purchase_status=status,
        )
        LicenseExportItemModel.objects.create(license=lic, norm_class=norms[norm], cif_fc=Decimal("1000"))
        code, _ = HSCodeModel.objects.get_or_create(hs_code=hsn)
        LicenseImportItemsModel.objects.create(
            license=lic, serial_number=1, hs_code=code, description=description,
            quantity=Decimal("10"), available_quantity=Decimal("10"), cif_fc=Decimal("5"),
        )

    licence("PV-PKO-1", "E5", "15131100", "coconut oil")
    licence("PV-PKO-2", "E5", "15131100", "coconut oil")
    licence("PV-SUGAR", "E5", "17019900", "refined sugar")
    licence("PV-RUTILE", "A3627", "32061190", "Rutile, glass formers namely silica")
    licence("PV-OLD-PKO", "E5", "15131100", "coconut oil", expires_in=-90)  # expired too long ago for the pivot
    return True


@pytest.fixture
def admin():
    client = APIClient()
    client.force_authenticate(User.objects.create_superuser(username="pv-admin", email="pv@example.com", password="RoleP@ssw0rd123"))
    return client


def _rule(scope, category):
    return PivotCategoryRule.objects.get(norm_scope=scope, category=category)


def _preview(client, body):
    response = client.post(reverse(URL), body, format="json")
    assert response.status_code == 200, response.content
    return response.json()


def test_renaming_a_column_reports_exactly_the_dfias_in_it(admin, dfias):
    body = _preview(admin, {"id": _rule("", "PKO").id, "rule": {"category": "COCONUT"}})
    assert (body["moved_licences"], body["moved_lines"]) == (2, 2)
    [move] = body["moves"]
    assert (move["from"], move["to"], move["licences"]) == ("PKO", "COCONUT", 2)
    assert move["licence_numbers"] == ["PV-PKO-1", "PV-PKO-2"]  # the expired DFIA is not in the pivot
    assert move["examples"][0]["description"] == "coconut oil" and move["examples"][0]["norm"] == "E5"
    # nothing was saved and the live classification is untouched
    assert _rule("", "PKO").category == "PKO"
    assert classify_product("15131100", "coconut oil", "E5") == "PKO"


def test_deleting_a_rule_sends_its_lines_to_unclassified(admin, dfias):
    body = _preview(admin, {"delete_id": _rule("", "PKO").id})
    assert body["moved_licences"] == 2 and body["moves"][0]["from"] == "PKO" and body["moves"][0]["to"] is None
    assert PivotCategoryRule.objects.filter(pk=_rule("", "PKO").pk).exists()


def test_switching_a_rule_off_is_previewed_like_a_delete(admin, dfias):
    body = _preview(admin, {"id": _rule("", "PKO").id, "rule": {"is_active": False}})
    assert body["moved_licences"] == 2 and body["moves"][0]["to"] is None


def test_a_new_rule_is_previewed_before_it_exists(admin, dfias):
    rule = {"norm_scope": "", "priority": 1, "category": "SWEETENER", "key": "T.SW",
            "condition": {"op": "text_any", "value": ["sugar"]}}
    body = _preview(admin, {"rule": rule})
    assert [(m["from"], m["to"], m["licence_numbers"]) for m in body["moves"]] == [("SUGAR", "SWEETENER", ["PV-SUGAR"])]
    assert not PivotCategoryRule.objects.filter(category="SWEETENER").exists()


def test_a_change_that_moves_nothing_says_so(admin, dfias):
    body = _preview(admin, {"id": _rule("", "PKO").id, "rule": {"reason": "just a note"}})
    assert body["moved_licences"] == 0 and body["moves"] == [] and body["scanned_licences"] == 4


def test_a_norm_scoped_change_only_moves_that_norms_dfias(admin, dfias):
    body = _preview(admin, {"id": PivotCategoryRule.objects.get(key="A3627.SR01.RUTILE_GLASS_FORMERS").id, "rule": {"category": "RUTILE X"}})
    assert [(m["from"], m["to"], m["licence_numbers"]) for m in body["moves"]] == [("RUTILE", "RUTILE X", ["PV-RUTILE"])]


@pytest.mark.parametrize("body, status", [
    ({"id": 10**9, "rule": {"category": "X"}}, 404),
    ({"delete_id": 10**9}, 404),
    ({"delete_id": "abc"}, 400),
    ({}, 400),
    ({"rule": {"condition": {"op": "nope", "value": ["x"]}}, "id": None}, 400),
])
def test_bad_requests_are_rejected(admin, dfias, body, status):
    if body.get("id") is None and "rule" in body:
        body = {"rule": {"norm_scope": "", "priority": 1, "category": "X", **body["rule"]}}
    assert admin.post(reverse(URL), body, format="json").status_code == status


def test_viewers_cannot_preview():
    viewer = User.objects.create_user(username="pv-viewer", email="pvv@example.com", password="RoleP@ssw0rd123")
    viewer.groups.add(Group.objects.get_or_create(name="LICENSE_VIEWER")[0])
    client = APIClient()
    client.force_authenticate(viewer)
    assert client.post(reverse(URL), {"delete_id": 1}, format="json").status_code == 403


# --- reorder preview ----------------------------------------------------------------------

def _generic_ids():
    return list(PivotCategoryRule.objects.filter(norm_scope="", stage=0).order_by("priority", "id").values_list("id", flat=True))


def test_reordering_is_previewed_without_saving(admin, dfias):
    # A line matching both rules goes to whichever is first, so swapping them moves exactly that DFIA.
    PivotCategoryRule.objects.create(norm_scope="", priority=1, category="SWEETENER", key="T.SW",
                                     condition={"op": "text_any", "value": ["sugar"]})
    LicenseImportItemsModel.objects.filter(license__license_number="PV-SUGAR").update(description="dietary fibre with sugar", hs_code=HSCodeModel.objects.get_or_create(hs_code="08021100")[0])
    ids = _generic_ids()
    sweet, fibre = (PivotCategoryRule.objects.get(norm_scope="", category=c).id for c in ("SWEETENER", "DIETARY FIBRE"))
    assert ids.index(sweet) < ids.index(fibre)  # SWEETENER wins today
    swapped = [fibre if i == sweet else sweet if i == fibre else i for i in ids]

    body = _preview(admin, {"reorder": {"norm_scope": "", "stage": 0, "ids": swapped}})
    assert [(m["from"], m["to"], m["licence_numbers"]) for m in body["moves"]] == [("SWEETENER", "DIETARY FIBRE", ["PV-SUGAR"])]
    assert _generic_ids() == ids  # nothing was renumbered


def test_an_unchanged_order_moves_nothing(admin, dfias):
    assert _preview(admin, {"reorder": {"norm_scope": "", "stage": 0, "ids": _generic_ids()}})["moved_licences"] == 0


@pytest.mark.parametrize("mutate", [lambda ids: ids[:-1], lambda ids: ids + [ids[0]], lambda ids: ids + [10**9]])
def test_a_stale_reorder_preview_is_a_conflict(admin, dfias, mutate):
    response = admin.post(reverse(URL), {"reorder": {"norm_scope": "", "stage": 0, "ids": mutate(_generic_ids())}}, format="json")
    assert response.status_code == 409


def test_a_malformed_reorder_preview_is_a_bad_request(admin, dfias):
    assert admin.post(reverse(URL), {"reorder": {"norm_scope": "", "stage": "x", "ids": [1]}}, format="json").status_code == 400
