"""Validation rules. Returns issues; never edits extracted values."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .evidence import to_date

MANDATORY = ("licence_number", "issue_date", "expiry_date", "exporter_name", "cif_inr")


def _issue(code, severity, field, message, pages=()):
    return {"code": code, "severity": severity, "field": field, "message": message, "pages": sorted(set(pages))}


def validate(extracted: dict, pages_text: dict[int, str], existing_licence_numbers=frozenset()) -> list[dict]:
    f, cand, items = extracted["fields"], extracted["candidates"], extracted["items"]
    out = []

    for name in MANDATORY:  # 8: missing mandatory fields
        if not f.get(name):
            out.append(_issue("missing_field", "error" if name == "licence_number" else "warning", name, f"{name} not found in document"))

    for name, values in cand.items():  # 9: conflicting values across pages
        if len(values) > 1:
            out.append(_issue("conflict", "error" if name == "licence_number" else "warning", name,
                              f"{name} read differently on different pages: " + "; ".join(f"{v} (p{','.join(map(str, p))})" for v, p in values.items()),
                              [pg for p in values.values() for pg in p]))

    no = f.get("licence_number")  # 1: normalised number
    if no and not re.fullmatch(r"\d{10}", no):
        out.append(_issue("bad_licence_number", "error", "licence_number", f"'{no}' is not a 10-digit licence number"))
    if no and no in existing_licence_numbers:
        out.append(_issue("duplicate_licence", "error", "licence_number", f"licence {no} already exists in the system"))

    issue, expiry = f.get("issue_date"), f.get("expiry_date")  # 2,3: dates
    di, de = to_date(issue), to_date(expiry)
    if issue and not di:
        out.append(_issue("bad_date", "error", "issue_date", f"unparseable issue date '{issue}'"))
    if expiry and not de:
        out.append(_issue("bad_date", "error", "expiry_date", f"unparseable expiry date '{expiry}'"))
    if di and de and de < di:
        out.append(_issue("expiry_before_issue", "error", "expiry_date", f"expiry {expiry} precedes issue {issue}"))

    for name in ("cif_inr", "cif_fc"):  # 4: numeric
        if f.get(name):
            try:
                if Decimal(f[name]) <= 0:
                    raise InvalidOperation
            except InvalidOperation:
                out.append(_issue("bad_number", "error", name, f"{name} '{f[name]}' is not a positive number"))

    seen = {}  # 7: duplicate import items
    for it in items:
        key = (it["hs_code"], it["quantity"], it["description"])
        if key in seen and seen[key] != it["source_page"]:
            continue  # same list repeated on another page (amendment/annexure) is expected, not a duplicate
        if key in seen:
            out.append(_issue("duplicate_item", "warning", "items", f"item {it['hs_code']} qty {it['quantity']} listed twice on p{it['source_page']}", [it["source_page"]]))
        seen[key] = it["source_page"]
    for it in items:
        if not it["quantity"]:
            out.append(_issue("item_missing_quantity", "warning", "items", f"item {it['hs_code']} has no readable quantity", [it["source_page"]]))

    for name, pgs in extracted["sources"].items():  # 10: compare with source evidence
        value = f.get(name)
        if value and name in ("licence_number", "file_number") and not any(value in pages_text.get(p, "") for p in pgs):
            out.append(_issue("not_in_source", "error", name, f"{name} '{value}' not present on cited page(s) {pgs}", pgs))
    return out
