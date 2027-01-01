"""Read-only derived mapping status for licence import rows (no storage, no writes).

Owner policy: missing HSN/SION => still mapped, flagged NOT_VERIFIED; only real ambiguity is flagged.
method/confidence/approval are not stored anywhere (OD-4), so they are not returned.
"""
from __future__ import annotations

MAPPED, NOT_VERIFIED, MULTI_MATCH, UNMAPPED = "MAPPED", "NOT_VERIFIED", "MULTI_MATCH", "UNMAPPED"


def classify_import_item(item, *, sion_known: bool) -> dict:
    """`item.items` should be prefetched by the caller."""
    linked = sorted(item.items.all(), key=lambda i: (i.name, i.pk))
    hs_known = bool(item.hs_code_id)
    if not linked:
        status, reason = UNMAPPED, "No item name is linked."
    elif len(linked) > 1:
        status, reason = MULTI_MATCH, "More than one item name is linked; review needed."
    elif hs_known and sion_known:
        status, reason = MAPPED, ""
    else:
        missing = [n for n, ok in (("HSN", hs_known), ("SION", sion_known)) if not ok]
        status, reason = NOT_VERIFIED, f"Linked, but {' and '.join(missing)} missing."
    return {"status": status, "items": [{"id": i.pk, "name": i.name} for i in linked], "reason": reason}


def mapping_review(license_obj) -> dict:
    from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel

    sion_known = LicenseExportItemModel.objects.filter(
        license=license_obj, norm_class__isnull=False).exists()
    rows = (LicenseImportItemsModel.objects.filter(license=license_obj)
            .select_related("hs_code").prefetch_related("items").order_by("serial_number", "pk"))
    out = [{"import_item_id": r.pk, "serial_number": r.serial_number,
            "hs_code": r.hs_code.hs_code if r.hs_code_id else "", "description": r.description or "",
            **classify_import_item(r, sion_known=sion_known)} for r in rows]
    counts = {s: 0 for s in (MAPPED, NOT_VERIFIED, MULTI_MATCH, UNMAPPED)}
    for r in out:
        counts[r["status"]] += 1
    return {"license": {"id": license_obj.pk, "license_number": license_obj.license_number},
            "counts": counts, "import_items": out}
