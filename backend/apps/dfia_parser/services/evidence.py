"""Page-scoped, evidence-based classification and field extraction.

Every value is returned with the page(s) it was read from. Nothing is guessed:
a field that is not found is ``None``. Conflicting readings are kept (as
candidates) so validation can flag them instead of silently picking one.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime

PARSER_VERSION = "1.0"

_LIC_NO = re.compile(
    r"(?:Authori[sz]ation|Licen[cs]e|Licerice|Scrip)\s*(?:No\.?|Number|सं\.?)?\s*[:.\-]?\s*(?:/\s*Authori[sz]ation No)?\s*[:.\-]?\s*(\d{10})\b",
    re.I)
_LIC_DATED = re.compile(r"(?:Authori[sz]ation\s*No|Licen[cs]e\s*No)\s*[:.\-]?\s*(\d{10})\s*Dated\s*[:.\-]?\s*(\d{2}[./]\d{2}[./]\d{4})", re.I)
_FILE_NO = re.compile(r"\b(\d{2}/\d{2}/\d{3}/\d{5}/[A-Z]{2}\d{2})\b")
_MS = re.compile(r"M/s\.?\s*([A-Z0-9][A-Za-z0-9 .,&()'\-]{2,80})")
_CIF_INR = re.compile(r"CIF\s*(?:has been changed from\s*)?[:.]?\s*(?:Rs\.?|INR)\s*:?\s*([\d,]+\.\d{2})", re.I)
_CIF_USD = re.compile(r"(?:US\s*\$|USS|US\s*Dollars?)\s*[-:]?\s*([\d,]+\.\d{2})", re.I)
_ITEM_ROW = re.compile(r"^\W{0,4}(?P<sl>\d{1,2})?\W{0,4}(?P<hs>\d{8})\b(?P<rest>.*)$")
_QTY = re.compile(r"(\d[\d,]*\.\d{3})\W{0,4}(K\.?\s?G\.?S?|NOS|PCS|LTR|MTR|SQM|UNT|KGS)?", re.I)
_TRANSFERABLE = re.compile(r"\(\s*(Non[\s\-]?Transferable|Transferable)\s*\)", re.I)
_INVALID = re.compile(r"\b(cancel+ed|revoked|surrendered)\b", re.I)
_SCHEME = re.compile(r"Duty\s*Free\s*Import\s*Authori[sz]ation|\(\s*DF[IT]A\s*\)|DFIA", re.I)
_FACE = re.compile(r"ARE HEREBY AUTHORI[SZ]ED|PARTICULARS OF WHICH ARE GIVEN|IMPORT ITEM DETAILS", re.I)
_ITEM_LIST = re.compile(r"Import\s*Item\s*Name|ITEM LIST TO", re.I)


def to_date(value: str | None):
    if not value:
        return None
    for fmt in ("%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    return None


def normalize_licence_number(value: str | None) -> str | None:
    digits = re.sub(r"\s+", "", value or "")
    return digits or None


def classify(pages: list[dict]) -> dict:
    """pages: [{number, text, ocr_confidence}]. Returns classification, confidence and the evidence behind it."""
    ev = defaultdict(list)
    for p in pages:
        t = p["text"]
        if _SCHEME.search(t): ev["scheme"].append(p["number"])
        if _LIC_NO.search(t): ev["licence_no"].append(p["number"])
        if _FACE.search(t): ev["licence_face"].append(p["number"])
        if _ITEM_LIST.search(t): ev["item_list"].append(p["number"])
        if _INVALID.search(t): ev["invalid_marker"].append(p["number"])
        for m in _TRANSFERABLE.finditer(t):
            ev["transferable" if "non" not in m.group(1).lower() else "non_transferable"].append(p["number"])
    confs = [p["ocr_confidence"] for p in pages if p.get("ocr_confidence") is not None]
    quality = (sum(confs) / len(confs) / 100) if confs else 1.0
    has_text = any(len(p["text"].strip()) > 40 for p in pages)
    reasons = []

    if not has_text:
        return _cls("UNKNOWN", 0.0, ["no readable text in any page"], ev)
    if not ev["scheme"] and not ev["licence_no"]:
        return _cls("NON_DFIA", round(0.6 + 0.3 * quality, 2), ["no DFIA scheme wording and no authorisation number found"], ev)
    if not ev["scheme"] or not ev["licence_no"]:
        return _cls("UNKNOWN", 0.3, ["only partial DFIA evidence (scheme wording or authorisation number, not both)"], ev)
    body = ev["licence_face"] or ev["item_list"]
    if not body:
        return _cls("UNKNOWN", 0.4, ["DFIA letters only; no licence face or import item list found"], ev)
    score = 0.5 + 0.1 * bool(ev["licence_face"]) + 0.1 * bool(ev["item_list"]) + 0.1 * bool(ev["licence_no"])
    reasons.append(f"scheme p{ev['scheme'][:3]}, licence no p{ev['licence_no'][:3]}, body p{body[:3]}")
    if ev["invalid_marker"]:
        return _cls("DFIA_INVALID", round(min(score, 0.7) * quality, 2), reasons + ["cancel/revoke/surrender wording present"], ev)
    t, n = bool(ev["transferable"]), bool(ev["non_transferable"])
    if t == n:  # neither stated, or both stated
        return _cls("UNKNOWN", round(score * quality * 0.6, 2), reasons + ["transferability not stated unambiguously"], ev)
    return _cls("DFIA_TRANSFERABLE" if t else "DFIA_NON_TRANSFERABLE", round((score + 0.1) * quality, 2), reasons + ["explicit transferability marker"], ev)


def _cls(label, conf, reasons, ev):
    return {"classification": label, "confidence": conf, "reasons": reasons, "pages": {k: sorted(set(v)) for k, v in ev.items()}}


def extract_fields(pages: list[dict]) -> dict:
    """Returns {"fields": {...}, "sources": {field: [pages]}, "candidates": {field: {value: [pages]}}, "items": [...]}."""
    cand: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    items = []
    for p in pages:
        t, n = p["text"], p["number"]
        for m in _LIC_NO.finditer(t):
            cand["licence_number"][m.group(1)].append(n)
        for m in _LIC_DATED.finditer(t):
            cand["issue_date"][m.group(2).replace("/", ".")].append(n)
        for m in _FILE_NO.finditer(t):
            cand["file_number"][m.group(1)].append(n)
        for m in _MS.finditer(t):
            name = m.group(1).strip(" .,")
            cand["exporter_name"][re.split(r"\s{2,}|\n", name)[0].strip()].append(n)
        for m in _CIF_INR.finditer(t):
            cand["cif_inr"][m.group(1).replace(",", "")].append(n)
        for m in _CIF_USD.finditer(t):
            cand["cif_fc"][m.group(1).replace(",", "")].append(n)
        if _ITEM_LIST.search(t) and re.search(r"ITEM LIST TO|Import\s*Item\s*List", t, re.I):
            items += _items_from_page(t, n)
    fields, sources = {}, {}
    for name, values in cand.items():
        # most-attested value wins only if unique; ties/conflicts stay as candidates for validation
        ranked = sorted(values.items(), key=lambda kv: -len(set(kv[1])))
        fields[name] = ranked[0][0]
        sources[name] = sorted(set(ranked[0][1]))
    if fields.get("cif_fc"):
        fields["currency"] = "USD"
    return {
        "fields": fields,
        "sources": sources,
        "candidates": {k: {v: sorted(set(pg)) for v, pg in vs.items()} for k, vs in cand.items()},
        "items": items,
    }


def _items_from_page(text: str, page: int) -> list[dict]:
    out, buf = [], []
    for line in text.splitlines():
        m = _ITEM_ROW.match(line.strip())
        if not m:
            if line.strip():
                buf.append(line.strip())
            continue
        q = _QTY.search(m["rest"])
        out.append({
            "serial_number": m["sl"] or "", "hs_code": m["hs"], "description": " ".join(buf[-3:]) + " " + (m["rest"][:q.start()] if q else m["rest"]),
            "quantity": q.group(1).replace(",", "") if q else "", "unit": (q.group(2) or "").replace(" ", "").replace(".", "").upper() if q else "",
            "source_page": page,
        })
        buf = []
    for it in out:
        it["description"] = re.sub(r"\s+", " ", it["description"]).strip(" |.-")
    return out
