"""Single read-only classification result for licence import items.

Wraps (does not replace) the two existing resolvers so mapping, planning and Item Pivot can share one answer:
canonical Item Name identity (`load_source_identities`: override > norm approval > Description+HSN approval > legacy
link) and product category (`classify_product`). No fuzzy matching, no writes, no new store.
"""
from dataclasses import dataclass

from apps.license.services.item_pivot_mapping_identity import load_source_identities
from apps.license.services.product_classification import classify_product

MAPPED, CONFLICT, REVIEW, UNMAPPED = "MAPPED", "CONFLICT", "REVIEW", "UNMAPPED"


@dataclass(frozen=True)
class Classification:
    import_item_id: int
    status: str
    item_name_ids: frozenset[int]
    item_name: str  # "" unless exactly one canonical item
    product_group: str | None
    source: str  # ROW_OVERRIDE | NORM_APPROVAL | APPROVAL | LEGACY_LINK | REAPPROVAL
    reason: str


def product_group(hsn: str, description: str, norm: str = "") -> str | None:
    """The one entry point for HSN + description + norm -> product group (same result as `classify_product`)."""
    return classify_product(hsn, description, norm)


def classify_import_items(sources, *, norm_by_license=None) -> dict[int, Classification]:
    """Classify import items in bulk (one identity load). Unmatched rows are kept, never dropped.

    `sources` need `hs_code` select_related; `norm_by_license` maps licence id -> SION norm code for the product group.
    """
    sources = list(sources)
    identities = load_source_identities(sources)
    norms = norm_by_license or {}
    out = {}
    for src in sources:
        names = identities.sources[src.pk]
        if names.unique:
            status = MAPPED
        elif len(names.ids) > 1:
            status = CONFLICT  # surfaced, never silently picked
        elif names.reason.endswith("requires_review") or names.reason == "item_name_not_valid_for_norm":
            status = REVIEW
        else:
            status = UNMAPPED
        hsn = getattr(src.hs_code, "hs_code", "") or ""
        out[src.pk] = Classification(
            import_item_id=src.pk, status=status, item_name_ids=names.ids,
            item_name=identities.names[next(iter(names.ids))] if names.unique else "",
            product_group=product_group(hsn, src.description or "", norms.get(src.license_id, "")),
            source=names.source, reason="" if status == MAPPED else names.reason,
        )
    return out
