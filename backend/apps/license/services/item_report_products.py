"""Product-wise Item Report, built on the canonical Item Pivot engine (owner decision 2026-11-20).

There is NO second aggregation here. For every selected norm the report is ``ItemPivotReportView().generate_report`` (the
canonical ``ItemPivotService`` projection, incl. owner decisions D1-D3 apportionment); the selected licence rows are then
projected with ``project_item_summary`` — the same function that produces the Item Pivot Item Summary / Total Summary — and
this module only renames and formats its fields.

Filter mapping (see ``docs/decisions/2026-11-20-item-pivot-attribution-owner-decisions-d1-d4.md``):

=====================================  =====================================================================================
``license_status`` / ``expiry_date_*`` /  passed to the pivot selection (``select_pivot_licenses``) unchanged
``company_ids`` / ``exclude_company_ids``
/ ``purchase_status`` / ``min_balance``
``norms``                              one pivot report per norm (``sion_norm``); default = every norm with a licence
``notification_numbers``               licence ROWS are filtered before projecting (the pivot has no such parameter)
``license_numbers``                    licence ROWS are filtered before projecting (exact match)
``item_names`` / ``hsn_code`` /        identity filters: a whole product (Item Name x SION) is kept or dropped; its figures are
``planning_status``                    never recomputed, so nothing is filtered after summing
=====================================  =====================================================================================

A licence that carries several selected norms is projected once (first norm, alphabetical) so it is never double counted.
"""
from collections import OrderedDict, defaultdict
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Exists, F, OuterRef

from apps.license.services.item_report_matching import match_items, parse_rule

from apps.license.services.item_pivot_item_summary import (
    NO_ITEM_NAME_CATEGORY,
    _identity_pieces,
    identity_key_text,
    piece_identity_key,
    project_item_summary,
)

PLANNING_STATUSES = ("all", "planned", "unplanned")
ZERO_QTY, ZERO_CIF = Decimal("0.000"), Decimal("0.00")
QTY_Q, CIF_Q = Decimal("0.001"), Decimal("0.01")

# product field -> (pivot item-summary row field, kind). Order = the JSON / Excel column order of the metric block.
METRICS = (
    ("total_qty", "total_qty", "qty"), ("total_cif", "item_total_cif", "cif"),
    ("allotted_qty", "allotted_qty", "qty"), ("allotted_cif", "allotted_cif", "cif"),
    ("debited_qty", "boe_used_qty", "qty"), ("debited_cif", "boe_used_cif", "cif"),
    ("invoice_qty", "billed_qty", "qty"), ("invoice_cif", "billed_cif", "cif"),
    ("balance_qty", "available_qty", "qty"), ("balance_cif", "capacity_balance_cif", "cif"),
    ("planned_qty", "planned_qty", "qty"), ("planned_cif", "planned_cif", "cif"),
)
METRIC_FIELDS = tuple(name for name, _, _ in METRICS)
PRODUCT_FIELDS = ("key", "canonical_item_id", "item_name", "sion", "product_category", "hsn_codes", "license_count", "units",
                  "mixed_units", "is_planned") + METRIC_FIELDS


class FilterError(ValueError):
    """A request filter that cannot be applied (rendered as HTTP 400 by the view)."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def _csv(value):
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _ids(field, value):
    try:
        return [int(part) for part in _csv(value)]
    except ValueError:
        raise FilterError(field, "Must be a comma-separated list of integer ids.")


def _iso(field, value):
    if value:
        try:
            date.fromisoformat(value)
        except ValueError:
            raise FilterError(field, "Must be YYYY-MM-DD.")
    return value or None


def parse_filters(query):
    """Validated filter dict from a QueryDict (``request.GET``)."""
    try:
        min_balance = int(query.get("min_balance") or 200)
    except ValueError:
        raise FilterError("min_balance", "Must be an integer.")
    try:
        min_avail_qty = Decimal(query.get("min_avail_qty") or "0")
        if not min_avail_qty.is_finite():
            raise ValueError
    except (ArithmeticError, ValueError) as exc:
        raise FilterError("min_avail_qty", "Must be a finite number.") from exc
    planning_status = (query.get("planning_status") or "planned").strip().lower()
    if planning_status not in PLANNING_STATUSES:
        raise FilterError("planning_status", f"Must be one of: {', '.join(PLANNING_STATUSES)}.")
    _ids("company_ids", query.get("company_ids"))
    _ids("exclude_company_ids", query.get("exclude_company_ids"))
    try:
        rule = parse_rule(query.get("rule"))
    except ValidationError as exc:
        raise FilterError("rule", " ".join(exc.messages)) from exc
    return {
        "min_avail_qty": min_avail_qty,
        "is_restricted": query.get("is_restricted"),
        "search": (query.get("search") or "").strip(),
        "rule": query.get("rule") or "",
        "_compiled_rule": rule,
        "license_status": query.get("license_status") or "active",
        "expiry_date_from": _iso("expiry_date_from", query.get("expiry_date_from")),
        "expiry_date_to": _iso("expiry_date_to", query.get("expiry_date_to")),
        "company_ids": query.get("company_ids") or None,
        "exclude_company_ids": query.get("exclude_company_ids") or None,
        "purchase_status": query.get("purchase_status") or None,
        "notification_numbers": _csv(query.get("notification_numbers")),
        "min_balance": min_balance,
        "norms": _csv(query.get("norms")),
        "item_names": _ids("item_names", query.get("item_names")),
        "hsn_code": (query.get("hsn_code") or "").strip(),
        "license_numbers": _csv(query.get("license_numbers")),
        "unmapped_items": query.get("unmapped_items") == "1",
        "planning_status": planning_status,
    }


def _text_or_none(value):
    return None if value is None else str(value)


def _selected_norms(filters):
    if filters["norms"]:
        return sorted(dict.fromkeys(filters["norms"]))
    from apps.license.models import LicenseExportItemModel

    return sorted(
        LicenseExportItemModel.objects.filter(norm_class__isnull=False)
        .order_by().values_list("norm_class__norm_class", flat=True).distinct()
    )


def select_licence_rows(filters, trace_rows=False):
    """The pivot's licence rows for this scope (one canonical report per norm) plus the pivot's own item-summary rows.

    Returns ``(norms, licence_rows, pivot_rows)``. ``pivot_rows`` are the pivot's Total Summary rows (``grand_total``) when the
    projected licences are exactly the pivot's licences, else a projection of the same kept rows — the comparator the
    reconciliation block checks the product totals against.
    """
    from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel, SionPlanningRule
    from apps.license.services.balance_calculator import LicenseBalanceCalculator
    from apps.license.services.item_pivot_selection import pivot_license_scope, select_pivot_licenses
    from apps.license.services.item_pivot_service import ItemPivotService

    norms = _selected_norms(filters)
    notifications = set(filters["notification_numbers"])
    license_numbers = set(filters["license_numbers"])
    seen, kept, pivot_rows, pivot_licence_count, used_norms = set(), [], [], 0, []
    licence_scope = pivot_license_scope(license_numbers=license_numbers, **{
        field: filters[field] for field in (
            "company_ids", "exclude_company_ids", "license_status",
            "expiry_date_from", "expiry_date_to", "purchase_status",
        )
    })
    if filters.get("search") or filters.get("is_restricted") in ("true", "false"):
        import_scope = match_items(
            LicenseImportItemsModel.objects.filter(license_id=OuterRef("pk")),
            filters.get("search", ""), restricted=filters.get("is_restricted"),
        )
        licence_scope = licence_scope.filter(Exists(import_scope))
    candidate_pairs = list(
        LicenseExportItemModel.objects.filter(license__in=licence_scope, norm_class__norm_class__in=norms)
        .order_by().values_list("norm_class__norm_class", "license_id").distinct()
    )
    balance_components = {}
    financial_balances = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(
        {licence_id for _, licence_id in candidate_pairs}, components=balance_components,
    )
    qualified_by_norm = defaultdict(list)
    minimum = Decimal(filters["min_balance"])
    for norm, licence_id in candidate_pairs:
        if financial_balances.get(licence_id, ZERO_CIF) >= minimum:
            qualified_by_norm[norm].append(licence_id)
    active_rules = SionPlanningRule.objects.effective_on().filter(is_active=True).select_related("sion").prefetch_related(
        "unit_value_rows", "percentage_rows",
    )
    for norm in norms:
        ids = qualified_by_norm.get(norm)
        if not ids:
            continue
        licences = select_pivot_licenses(sion_norm=norm, include_norm_links=True, qualified_license_ids=ids)
        if not licences:
            continue
        report = ItemPivotService.build(
            licences, trace_rows=trace_rows, financial_balances=financial_balances,
            product_projection=True, balance_components=balance_components, active_rules=active_rules,
        )
        norm_rows = 0
        for group in report["notification_groups"]:
            for licence in group["licenses"]:
                norm_rows += 1
                if licence["license_id"] in seen:
                    continue
                if notifications and group["notification_number"] not in notifications:
                    continue
                if license_numbers and licence["license_number"] not in license_numbers:
                    continue
                seen.add(licence["license_id"])
                kept.append(licence)
        if norm_rows:
            used_norms.append(norm)
            pivot_licence_count += norm_rows
            pivot_rows.extend(report["grand_total"]["item_summary"])
    if len(kept) != pivot_licence_count:
        pivot_rows = project_item_summary(kept)["item_summary"]
    return used_norms, kept, pivot_rows


def _identity_filter(filters):
    ids, hsn = set(filters["item_names"]), filters["hsn_code"].lower()
    unmapped = filters.get("unmapped_items")

    def keep(row):
        if unmapped and row["canonical_item_id"] is not None:
            return False
        if ids and row["canonical_item_id"] not in ids:
            return False
        return not hsn or any(hsn in str(code).lower() for code in row.get("hsn_codes") or [])

    return keep


def _quantize(value, kind):
    return str(Decimal(str(value)).quantize(QTY_Q if kind == "qty" else CIF_Q))


def _product(row):
    product = {
        "key": row["identity_key"], "canonical_item_id": row["canonical_item_id"], "item_name": row["item_name"], "sion": row["sion"],
        "product_category": row["product_category"], "hsn_codes": row["hsn_codes"], "license_count": row["license_count"],
        "units": row["units"], "mixed_units": row["mixed_units"], "is_planned": row["is_planned"],
    }
    for name, source, _kind in METRICS:
        product[name] = row.get(source)  # None stays None: missing, not 0
    return product


def _sum_metrics(rows, field_of):
    """{metric: str | None} - Decimal sums of already quantized rows; None when no row carries the figure."""
    totals = {}
    for name, _source, kind in METRICS:
        present = [Decimal(str(value)) for value in (field_of(row, name) for row in rows) if value is not None]
        totals[name] = _quantize(sum(present, Decimal("0")), kind) if present else None
    return totals


def build_products(filters, *, include_items=False):
    """The JSON contract of ``GET reports/item-report/products/``."""
    norms, licence_rows, pivot_rows = select_licence_rows(filters)
    if not include_items and not _has_import_filters(filters):
        return _assemble(filters, norms, licence_rows, pivot_rows)
    keys_by_item, candidates, quantities = _matching_import_rows(filters, licence_rows)
    report = _assemble(filters, norms, licence_rows, pivot_rows, _matching_product_keys(filters, keys_by_item, candidates))
    if include_items:
        product_keys = {product["key"] for product in report["products"]}
        report["items"] = _licence_list(licence_rows, keys_by_item, candidates, quantities, product_keys)
    return report


def _matching_import_rows(filters, licence_rows):
    """Scope original import IDs without changing the pivot's attribution."""
    from apps.license.models import LicenseImportItemsModel
    from apps.license.services.item_live_values import item_available_qty_map

    keys_by_item = {}
    for licence in licence_rows:
        for cell in licence["items"].values():
            for piece in _identity_pieces(cell):
                key = identity_key_text(piece_identity_key(piece))
                for source in _piece_import_items(piece, piece.get("sion") or ""):
                    if source["import_item_id"] is not None:
                        keys_by_item.setdefault(source["import_item_id"], set()).add(key)

    candidates = LicenseImportItemsModel.objects.filter(pk__in=keys_by_item)
    candidates = match_items(
        candidates, filters.get("search", ""), filters.get("_compiled_rule"), restricted=filters.get("is_restricted"),
    )
    items = list(candidates.only("license_id", "quantity", "cif_inr", "cif_fc", "condition_type")) if keys_by_item else []
    quantities = None
    minimum = filters.get("min_avail_qty", 0)
    if minimum:
        quantities = item_available_qty_map(items)
        items = [item for item in items if quantities.get(item.pk, 0) >= minimum]
    return keys_by_item, items, quantities


def _has_import_filters(filters):
    return bool(filters.get("search") or filters.get("_compiled_rule") or filters.get("min_avail_qty")
                or filters.get("is_restricted") in ("true", "false"))


def _matching_product_keys(filters, keys_by_item, candidates):
    if _has_import_filters(filters):
        return {key for item in candidates for key in keys_by_item[item.pk]}
    return None


def _licence_list(licence_rows, keys_by_item, candidates, quantities, product_keys):
    """Read display fields for the original import rows selected by the report."""
    from django.db.models import Sum
    from apps.license.models import LicenseImportItemsModel, LicenseItemPlan
    from apps.license.services.item_report_financials import table_financials

    financial_items = [item for item in candidates if keys_by_item[item.pk] & product_keys]
    if not financial_items:
        return []
    candidate_ids = [item.pk for item in financial_items]
    planned_cif = {
        (license_id, item_id): value or 0
        for license_id, item_id, value in LicenseItemPlan.objects.filter(
            import_item_id__in=candidate_ids, is_active=True, is_deleted=False, is_cancelled=False,
        ).order_by().values("license_id", "import_item_id").annotate(
            total=Sum("planned_cif_fc"),
        ).values_list("license_id", "import_item_id", "total")
    }
    balances = {row["license_id"]: Decimal(row["balance_cif"]) for row in licence_rows}
    financials = table_financials(financial_items, balances, planned_cif, quantities=quantities)

    mapping_names = defaultdict(list)
    links = (LicenseImportItemsModel.items.through.objects.filter(licenseimportitemsmodel_id__in=candidate_ids)
             .order_by("itemnamemodel__display_order", "itemnamemodel__group__name", "itemnamemodel__name")
             .values_list("licenseimportitemsmodel_id", "itemnamemodel_id", "itemnamemodel__name"))
    for import_id, name_id, name in links:
        mapping_names[import_id].append({"id": name_id, "name": name})

    items = (LicenseImportItemsModel.objects.filter(pk__in=candidate_ids)
             .order_by("license__license_expiry_date", "license_id", "serial_number", "pk")
             .values(
                 "id", "license_id", "serial_number",
                 license_number=F("license__license_number"), license_date=F("license__license_date"),
                 license_expiry_date=F("license__license_expiry_date"), ledger_date=F("license__balance__ledger_date"),
                 exporter_name=F("license__exporter__name"), archived_exporter_name=F("license__archived_exporter_name"),
                 hs_code_label=F("hs_code__hs_code"), product_description=F("description"),
             ))
    result = []
    for row in items:
        archived_name = row.pop("archived_exporter_name")
        if row["exporter_name"] is None:
            row["exporter_name"] = archived_name
        row["hs_code"] = row.pop("hs_code_label")
        row["item_names"] = mapping_names[row["id"]]
        row["product_keys"] = sorted(keys_by_item[row["id"]] & product_keys)
        result.append({**row, **financials[row["id"]]})
    return result


def _assemble(filters, norms, licence_rows, pivot_rows, matching_keys=None):
    identity_matches = _identity_filter(filters)

    def keep(row):
        return (matching_keys is None or row["identity_key"] in matching_keys) and identity_matches(row)

    projected = [row for row in project_item_summary(licence_rows)["item_summary"] if keep(row)]
    planned = sum(1 for row in projected if row["is_planned"])
    planning_counts = {"all": len(projected), "planned": planned, "unplanned": len(projected) - planned}
    status = filters["planning_status"]
    rows = [row for row in projected if status == "all" or row["is_planned"] == (status == "planned")]
    products = [_product(row) for row in rows]
    totals = _sum_metrics(products, lambda product, name: product[name])
    comparator = [row for row in pivot_rows if keep(row) and (status == "all" or row["is_planned"] == (status == "planned"))]
    sources = {name: source for name, source, _ in METRICS}
    pivot_totals = _sum_metrics(comparator, lambda row, name: row.get(sources[name]))
    metrics, reconciled = OrderedDict(), True
    for name in METRIC_FIELDS:
        report_value, pivot_value = totals[name], pivot_totals[name]
        difference = None if report_value is None and pivot_value is None else str(Decimal(report_value or "0") - Decimal(pivot_value or "0"))
        reconciled = reconciled and (difference is None or Decimal(difference) == 0)
        metrics[name] = {"item_report": report_value, "item_pivot": pivot_value, "difference": difference}
    return {
        "report_date": date.today().isoformat(),
        "scope": {"norms": norms, "licence_count": len(licence_rows), "filters": {
            key: value for key, value in filters.items() if not key.startswith("_")}},
        "products": products, "totals": totals, "planning_counts": planning_counts,
        "reconciliation": {"reconciled": reconciled, "metrics": metrics},
    }


# --- drill-down ------------------------------------------------------------------------------------------------------------

def _row(entry, kind):
    base = {"row_id": entry["row_id"], "import_item_id": entry.get("import_item_id"),
            "qty": entry["qty"], "cif": entry["cif"]}
    if entry.get("share") is not None:
        base["share"] = entry["share"]
    if kind == "BOE":
        return {"boe_id": entry["record_id"], "bill_of_entry_number": entry.get("reference") or "", "date": entry.get("date"), **base}
    if kind == "ALLOTMENT":
        return {"allotment_id": entry["record_id"], "reference": entry.get("reference") or "", **base, "outstanding": True}
    return {"invoice_id": entry["record_id"], "invoice_number": entry.get("reference") or "", "date": entry.get("date"),
            "line_id": base.pop("row_id"), **base}


def _piece_usage_rows(piece):
    """Transaction rows of one identity piece: the engine's traced rows, or the NOT ATTRIBUTED records."""
    if piece.get("unattributed"):
        return [{"kind": rec["kind"], "row_id": rec["row_id"], "record_id": rec["record_id"], "reference": rec.get("reference") or "",
                 "import_item_id": rec.get("import_item_id"),
                 "date": rec.get("date"), "qty": rec["qty"], "cif": rec["cif_fc"], "share": None} for rec in piece.get("unattributed_records", [])
                if rec["kind"] in ("BOE", "ALLOTMENT", "BILLED")]
    return list(piece.get("usage_rows") or [])


def _piece_import_items(piece, norm):
    if piece.get("unattributed"):
        return [{"import_item_id": rec["import_item_id"], "serial_number": rec.get("serial_number"), "description": rec.get("description"),
                 "hs_code": rec.get("hsn_code"), "norm": norm, "unit": rec.get("unit"), "total_qty": None, "total_cif": None}
                for rec in piece.get("unattributed_records", [])]
    return [{"import_item_id": src.get("import_item_id"), "serial_number": src.get("serial_number"), "description": src.get("description"),
             "hs_code": src.get("hsn_code"), "norm": norm, "unit": src.get("unit"),
             "total_qty": src.get("quantity"), "total_cif": src.get("cif_fc")}
            for src in (piece.get("identity_sources") or piece.get("source_items") or [])]


def build_trace(licence_rows):
    """{product key: [per-licence drill-down entry]} for every product of these (traced) licence rows."""
    entries = {}
    for licence in licence_rows:
        per_key = {}
        for whole_cell in (licence.get("items") or {}).values():
            for piece in _identity_pieces(whole_cell):
                key = identity_key_text(piece_identity_key(piece))
                bucket = per_key.setdefault(key, {"pieces": [], "rows": [], "import_items": OrderedDict()})
                bucket["pieces"].append(piece)
                bucket["rows"].extend(_piece_usage_rows(piece))
                for item in _piece_import_items(piece, piece.get("sion") or ""):
                    bucket["import_items"].setdefault(item["import_item_id"], item)
        for key, bucket in per_key.items():
            def total(field, kind, nullable=False, _pieces=bucket["pieces"]):
                present = [Decimal(str(piece.get(field))) for piece in _pieces if piece.get(field) is not None]
                if not present:
                    return None if nullable else _quantize(0, kind)
                return _quantize(sum(present, Decimal("0")), kind)

            boes = [_row(r, "BOE") for r in bucket["rows"] if r["kind"] == "BOE"]
            allotments = [_row(r, "ALLOTMENT") for r in bucket["rows"] if r["kind"] == "ALLOTMENT"]
            invoices = [_row(r, "BILLED") for r in bucket["rows"] if r["kind"] == "BILLED"]
            attributed = not bucket["pieces"][0].get("unattributed")
            entries.setdefault(key, []).append({
                "license_id": licence["license_id"], "license_number": licence["license_number"],
                "import_items": list(bucket["import_items"].values()), "boes": boes, "allotments": allotments, "invoices": invoices,
                "total_qty": total("adjusted_total_qty", "qty") if attributed else _quantize(0, "qty"),
                "total_cif": total("item_total_cif", "cif", nullable=True) if attributed else None,
                "debited_qty": total("debited_qty", "qty"), "debited_cif": total("boe_used_cif", "cif"),
                "allotted_qty": total("allotted_qty", "qty"), "allotted_cif": total("allotted_cif", "cif"),
                "invoice_qty": total("billed_qty", "qty"), "invoice_cif": total("billed_cif", "cif"),
                "balance_qty": total("available_qty", "qty") if attributed else _quantize(0, "qty"),
                "balance_cif": total("capacity_balance_cif", "cif", nullable=True) if attributed else None,
            })
    return entries


def _trace_scope(filters, licence_rows):
    if not _has_import_filters(filters):
        return None, None
    keys_by_item, candidates, _ = _matching_import_rows(filters, licence_rows)
    return {item.pk for item in candidates}, _matching_product_keys(filters, keys_by_item, candidates)


def _scoped_trace(licences, matching_ids):
    if matching_ids is None:
        return licences
    result = []
    for licence in licences:
        items = [item for item in licence["import_items"] if item["import_item_id"] in matching_ids]
        if items:
            result.append({**licence, "import_items": items})
    return result


def build_drilldown(filters, key):
    """The JSON contract of ``GET reports/item-report/products/drilldown/?key=``; None when the product is not in scope."""
    norms, licence_rows, pivot_rows = select_licence_rows(filters, trace_rows=True)
    matching_ids, matching_keys = _trace_scope(filters, licence_rows)
    report = _assemble(filters, norms, licence_rows, pivot_rows, matching_keys)
    product = next((p for p in report["products"] if p["key"] == key), None)
    if product is None:
        return None
    return {"product": product, "licences": _scoped_trace(build_trace(licence_rows).get(key, []), matching_ids)}


def build_products_with_detail(filters):
    """Products JSON plus the drill-down of every product (Excel export: one traced build, nothing recomputed)."""
    norms, licence_rows, pivot_rows = select_licence_rows(filters, trace_rows=True)
    matching_ids, matching_keys = _trace_scope(filters, licence_rows)
    report = _assemble(filters, norms, licence_rows, pivot_rows, matching_keys)
    trace = build_trace(licence_rows)
    detail = [{"product": product, "licences": _scoped_trace(trace.get(product["key"], []), matching_ids)} for product in report["products"]]
    return report, detail


DETAIL_COLUMNS = ("Product Key", "Item Name", "SION", "Licence Number", "Record Type", "Reference", "Date", "Row ID", "Qty", "CIF", "Share")


def detail_rows(detail):
    """Flat Licence-detail rows (one per BOE / allotment / invoice row) shared by the Excel sheet and its test."""
    out = []
    for entry in detail:
        product = entry["product"]
        for licence in entry["licences"]:
            for row in licence["boes"]:
                out.append([product["key"], product["item_name"], product["sion"], licence["license_number"], "BOE",
                            row["bill_of_entry_number"], row["date"], row["row_id"], row["qty"], row["cif"], row.get("share")])
            for row in licence["allotments"]:
                out.append([product["key"], product["item_name"], product["sion"], licence["license_number"], "ALLOTMENT",
                            row["reference"], None, row["row_id"], row["qty"], row["cif"], row.get("share")])
            for row in licence["invoices"]:
                out.append([product["key"], product["item_name"], product["sion"], licence["license_number"], "INVOICE",
                            row["invoice_number"], row["date"], row["line_id"], row["qty"], row["cif"], row.get("share")])
    return out


PRODUCT_COLUMNS = (
    ("key", "Product Key"), ("canonical_item_id", "Item ID"), ("item_name", "Item Name"), ("sion", "SION"), ("product_category", "Category"),
    ("hsn_codes", "HSN Codes"), ("license_count", "Licences"), ("units", "Units"), ("mixed_units", "Mixed Units"), ("is_planned", "Planned"),
    ("total_qty", "Total Qty"), ("total_cif", "Total CIF"), ("allotted_qty", "Allotted Qty"), ("allotted_cif", "Allotted CIF"),
    ("debited_qty", "Debited Qty"), ("debited_cif", "Debited CIF"), ("invoice_qty", "Invoice Qty"), ("invoice_cif", "Invoice CIF"),
    ("balance_qty", "Balance Qty"), ("balance_cif", "Balance CIF"), ("planned_qty", "Planned Qty"), ("planned_cif", "Planned CIF"),
)


def build_excel(report, detail):
    """Workbook bytes: 'Products' (JSON columns, same order, SUM totals row) + 'Licence detail' (drill-down rows)."""
    from io import BytesIO

    import openpyxl
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Font

    from apps.core.exporters.excel.cell_formats import (
        INTEGER_FORMAT, finalize_workbook, indian_number_format, to_number, write_date, write_number, write_sum, write_text,
    )

    def safe(value):
        return ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value

    bold = Font(bold=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Products"
    for col, (_field, label) in enumerate(PRODUCT_COLUMNS, start=1):
        ws.cell(row=1, column=col, value=label).font = bold
    kinds = {name: kind for name, _, kind in METRICS}
    for r, product in enumerate(report["products"], start=2):
        for col, (field, _label) in enumerate(PRODUCT_COLUMNS, start=1):
            cell, value = ws.cell(row=r, column=col), product[field]
            if field in kinds:
                number = to_number(value)
                write_number(cell, number, indian_number_format(number or 0, 3 if kinds[field] == "qty" else 2))
            elif field in ("canonical_item_id", "license_count"):
                write_number(cell, value, INTEGER_FORMAT)
            elif field in ("hsn_codes", "units"):
                write_text(cell, ", ".join(value))
            elif field in ("mixed_units", "is_planned"):
                cell.value = bool(value)
            else:
                write_text(cell, safe(value))
    first, last = 2, 1 + len(report["products"])
    total_row = last + 1
    ws.cell(row=total_row, column=1, value="TOTAL").font = bold
    for col, (field, _label) in enumerate(PRODUCT_COLUMNS, start=1):
        if field in kinds:
            cell = ws.cell(row=total_row, column=col)
            if report["totals"][field] is None:
                write_number(cell, None)  # missing, not 0
            else:
                number = to_number(report["totals"][field])
                write_sum(cell, first, last, indian_number_format(number, 3 if kinds[field] == "qty" else 2))
            cell.font = bold
    ws.freeze_panes = "A2"

    detail_ws = wb.create_sheet("Licence detail")
    for col, label in enumerate(DETAIL_COLUMNS, start=1):
        detail_ws.cell(row=1, column=col, value=label).font = bold
    for r, values in enumerate(detail_rows(detail), start=2):
        for col, (label, value) in enumerate(zip(DETAIL_COLUMNS, values), start=1):
            cell = detail_ws.cell(row=r, column=col)
            if label in ("Qty", "CIF"):
                number = to_number(value)
                write_number(cell, number, indian_number_format(number or 0, 3 if label == "Qty" else 2))
            elif label == "Row ID":
                write_number(cell, value, INTEGER_FORMAT)
            elif label == "Share":
                write_number(cell, value, "0.000000")
            elif label == "Date":
                write_date(cell, value)
            else:
                write_text(cell, safe(value))
    detail_ws.freeze_panes = "A2"
    finalize_workbook(wb)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


__all__ = ["FilterError", "NO_ITEM_NAME_CATEGORY", "PLANNING_STATUSES", "build_drilldown", "build_excel", "build_products",
           "build_products_with_detail", "detail_rows", "parse_filters"]
