"""T-01: BOE list/detail -- characterization (pinned JSON) + query-count ceilings.

The golden file was captured on the UNMODIFIED code (before the N+1 removal);
the optimised code must produce identical JSON.  Regenerate only deliberately:
``BOE_GOLDEN_WRITE=1 pytest apps/bill_of_entry/tests/test_boe_list_detail_perf.py -k golden``.
"""
import json
import os
from pathlib import Path

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.bill_of_entry.tests.boe_perf_scenario import build_scenario, build_wide_boe

GOLDEN = Path(__file__).parent / "golden" / "boe_list_detail.json"
LIST_URL = "bill_of_entry:bill-of-entries-list"
DETAIL_URL = "bill_of_entry:bill-of-entries-detail"


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _normalise(payload, boe_ids):
    """Replace DB-sequence-dependent ids with stable ordinals; drop timestamps."""
    boes = {pk: f"boe{i}" for i, pk in enumerate(sorted(boe_ids))}
    row_ids = sorted(RowDetails.objects.filter(bill_of_entry_id__in=boe_ids).values_list("id", flat=True))
    rows = {pk: f"row{i}" for i, pk in enumerate(row_ids)}
    item_ids = sorted(set(RowDetails.objects.filter(bill_of_entry_id__in=boe_ids).values_list("sr_number_id", flat=True)))
    items = {pk: f"item{i}" for i, pk in enumerate(item_ids)}
    lic_ids = sorted(set(RowDetails.objects.filter(bill_of_entry_id__in=boe_ids).values_list("sr_number__license_id", flat=True)))
    lics = {pk: f"lic{i}" for i, pk in enumerate(lic_ids)}
    comp_ids = sorted(set(BillOfEntryModel.objects.filter(id__in=boe_ids).values_list("company_id", flat=True)))
    comps = {pk: f"co{i}" for i, pk in enumerate(comp_ids)}

    def boe_obj(o):
        o = dict(o)
        o["id"] = boes[o["id"]]
        o["company"] = comps[o["company"]]
        o["company_name"] = "<co>"
        for k in ("created_on", "modified_on"):
            o.pop(k, None)
        for r in o.get("item_details", []):
            r["id"] = rows[r["id"]]
            r["sr_number"] = items[r["sr_number"]]
            r["source_row_id"] = items[r["source_row_id"]]
            r["license_id"] = lics[r["license_id"]]
        return o

    if "results" in payload:
        out = dict(payload)
        out["results"] = [boe_obj(o) for o in payload["results"]]
        for k in ("next", "previous"):
            out[k] = None if out.get(k) is None else "<url>"
        return out
    return boe_obj(payload)


def _snapshot():
    s = build_scenario(2)
    c = _client(s["user"])
    ids = s["boe_ids"]
    lst = c.get(reverse(LIST_URL))
    assert lst.status_code == 200, lst.content
    snap = {"list": _normalise(lst.json(), ids), "detail": {}}
    labels = {"shared": ids[0], "multi": ids[2], "hidden": ids[-1]}
    for label, pk in labels.items():
        r = c.get(reverse(DETAIL_URL, kwargs={"pk": pk}))
        assert r.status_code == 200, r.content
        snap["detail"][label] = _normalise(r.json(), ids)
    return snap


@pytest.mark.django_db
def test_boe_list_and_detail_json_matches_golden():
    snap = _snapshot()
    if os.environ.get("BOE_GOLDEN_WRITE") == "1":
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(snap, indent=1, sort_keys=False) + "\n")
    golden = json.loads(GOLDEN.read_text())
    assert snap == golden
    # Guard that the scenario really covers the required cases.
    multi = snap["detail"]["multi"]["item_details"]
    assert len({r["license_id"] for r in multi}) == 3
    assert any(r["authoritative_available_cif"] == "0" for r in multi)  # over-utilised licence
    assert snap["detail"]["hidden"]["invoice_no"] == "OTH"


def _list_nq(user):
    c = _client(user)
    with CaptureQueriesContext(connection) as ctx:
        r = c.get(reverse(LIST_URL))
    assert r.status_code == 200
    return len(ctx), len(r.json()["results"])


@pytest.mark.django_db
def test_list_query_count_does_not_grow_with_boes():
    s1 = build_scenario(2, tag="A")
    n1, rows1 = _list_nq(s1["user"])
    build_scenario(8, tag="B")  # 4x more BOEs/rows on the same page (page size permitting)
    n2, rows2 = _list_nq(s1["user"])
    assert rows2 > rows1
    assert n2 <= n1 + 5, (n1, rows1, n2, rows2)
    assert n2 <= 60, n2


@pytest.mark.django_db
def test_detail_query_count_does_not_grow_with_rows():
    small = build_wide_boe(3, tag="D")
    big = build_wide_boe(18, tag="E")
    s = build_scenario(1, tag="F")
    c = _client(s["user"])
    counts = []
    for boe in (small, big):
        with CaptureQueriesContext(connection) as ctx:
            r = c.get(reverse(DETAIL_URL, kwargs={"pk": boe.pk}))
        assert r.status_code == 200
        assert len(r.json()["item_details"]) == (3 if boe is small else 18)
        counts.append(len(ctx))
    assert counts[1] <= counts[0] + 5, counts
    assert counts[1] <= 60, counts
