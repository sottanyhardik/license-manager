"""Parent entitlement and verified child attribution for Item Pivot."""
from collections import defaultdict
from decimal import Decimal

from apps.core.models import ItemNameChildMembership, ItemNameModel, ItemNameNormMembership
from apps.license.models import LicenseImportItemsModel
from apps.license.services.balance_calculator import ItemBalanceCalculator, LicenseBalanceCalculator
from apps.license.services.item_group_attribution import load_attributions, load_parent_ids
from apps.license.services.item_pivot_mapping_identity import load_source_identities

ZERO = Decimal("0")


def _totals(rows):
    return sum((row.qty or ZERO for row in rows), ZERO), sum((row.cif_fc or ZERO for row in rows), ZERO)


def project_item_groups(items, plans, usage, trace_row):
    grouped_sources = set(
        LicenseImportItemsModel.items.through.objects.filter(
            licenseimportitemsmodel_id__in=[item.pk for item in items],
            itemnamemodel__sub_items__isnull=False,
        ).order_by().values_list("licenseimportitemsmodel_id", flat=True).distinct()
    )
    confirmed = {item.pk: item.confirmed_norm_parent_id for item in items if item.confirmed_norm_parent_id}
    candidates = [item for item in items if item.pk in grouped_sources or item.pk in confirmed]
    if not candidates:
        return {}, {}

    identities = load_source_identities(candidates)
    legacy_items = [item for item in candidates if item.pk not in confirmed]
    parent_ids = load_parent_ids(legacy_items, identities=identities)
    parent_ids = {pk: parent for pk, parent in parent_ids.items() if pk not in confirmed}
    norm_parents = ItemNameNormMembership.objects.select_related("norm").in_bulk(set(confirmed.values()))
    scoped_children = defaultdict(dict)
    for member in ItemNameChildMembership.objects.filter(
        norm_parent_id__in=norm_parents,
    ).select_related("product").order_by("product__name", "pk"):
        scoped_children[member.norm_parent_id][member.pk] = member
    for source_id, membership_id in confirmed.items():
        scope = norm_parents[membership_id]
        if scope.is_active and identities.sources[source_id].unique and scoped_children[membership_id]:
            parent_ids[source_id] = scope.parent_id

    exceptions = {}
    for item in candidates:
        if item.pk in parent_ids:
            continue
        if item.pk in confirmed and identities.sources[item.pk].unique:
            continue  # A confirmed standalone parent still uses the ordinary single-item matrix.
        exceptions[item.pk] = [
            {
                **trace_row("BOE", row, "bill_of_entry", item.pk, row.qty or ZERO, row.cif_fc or ZERO, None),
                "serial_number": item.serial_number,
                "exception": identities.sources[item.pk].reason or "unverified_parent",
            }
            for row in sorted(usage[item.pk]["boes"], key=lambda record: record.pk)
        ]

    legacy_children = defaultdict(dict)
    for child in ItemNameModel.objects.filter(
        parent_id__in={parent for source, parent in parent_ids.items() if source not in confirmed},
    ).order_by("name", "pk"):
        legacy_children[child.parent_id][child.pk] = child
    parent_ids = {source: parent for source, parent in parent_ids.items()
                  if source in confirmed or legacy_children.get(parent)}
    if not parent_ids:
        return {}, exceptions

    parents = ItemNameModel.objects.in_bulk(set(parent_ids.values()))
    plans_by_item = defaultdict(list)
    for plan in plans:
        if plan.import_item_id in parent_ids:
            plans_by_item[plan.import_item_id].append(plan)

    boes = [row for source in parent_ids for row in usage[source]["boes"]]
    allotments_by_item = defaultdict(list)
    licence_ids = {item.license_id for item in items if item.pk in parent_ids}
    allotments = list(
        LicenseBalanceCalculator.get_allotment_rows_bulk(licence_ids)
        .filter(item_id__in=parent_ids)
        .select_related("allotment")
    )
    for row in allotments:
        allotments_by_item[row.item_id].append(row)
    attributions = load_attributions(boes, allotments, parent_ids)

    grouped_items = [item for item in items if item.pk in parent_ids]
    remaining_quantities = ItemBalanceCalculator.calculate_unfloored_available_quantity_for_items(grouped_items)
    available_cif = ItemBalanceCalculator.calculate_item_attributed_balances_for_items(grouped_items)
    groups = {}
    for item in items:
        if item.pk not in parent_ids:
            continue
        parent = parents[parent_ids[item.pk]]
        scope = norm_parents.get(confirmed.get(item.pk))
        memberships = scoped_children[scope.pk] if scope else {}
        products = (
            {key: member.product for key, member in memberships.items()} if scope else legacy_children[parent.pk]
        )
        membership_by_product = {member.product_id: member.pk for member in memberships.values()}
        child_plans = defaultdict(list)
        other_plans = []
        for plan in plans_by_item[item.pk]:
            if scope:
                key = plan.child_membership_id
                if key is None and plan.norm_parent_id in (None, scope.pk):
                    key = membership_by_product.get(plan.item_name_id)
            else:
                key = plan.item_name_id if not plan.child_membership_id else None
            if key in products:
                child_plans[key].append(plan)
            else:
                other_plans.append(plan)
        child_usage = defaultdict(list)
        unresolved = []
        for kind, rows, header in (
            ("BOE", usage[item.pk]["boes"], "bill_of_entry"),
            ("ALLOTMENT", allotments_by_item[item.pk], "allotment"),
        ):
            for row in sorted(rows, key=lambda record: record.pk):
                attribution = attributions.get((kind, row.pk))
                transaction = trace_row(kind, row, header, item.pk, row.qty or ZERO, row.cif_fc or ZERO, None)
                if kind == "ALLOTMENT":
                    transaction["outstanding_qty"] = str(row.contributed_qty or ZERO)
                    transaction["outstanding_cif"] = str(row.contributed or ZERO)
                child_id = None
                if attribution:
                    child_id = attribution.child_membership_id if scope else attribution.child_id
                if child_id in products:
                    child_usage[child_id].append(transaction)
                else:
                    transaction["exception"] = (attribution.exception if attribution else None) or "unresolved_child"
                    unresolved.append(transaction)

        child_rows = []
        planned_qty = planned_cif = ZERO
        for key, child in products.items():
            allocations = child_plans[key]
            transactions = child_usage[key]
            active = child.is_active and not child.is_tombstone and (not scope or memberships[key].is_active)
            visible_plan = any(
                plan.planned_quantity > ZERO or (plan.allocation_provenance or {}).get("item_name_review")
                for plan in allocations
            )
            if not (transactions or (visible_plan if scope else active or allocations)):
                continue
            quantity = sum((plan.planned_quantity for plan in allocations), ZERO)
            cif = sum((plan.planned_cif_fc for plan in allocations), ZERO)
            boe_qty = sum((Decimal(tx["qty"]) for tx in transactions if tx["kind"] == "BOE"), ZERO)
            boe_cif = sum((Decimal(tx["cif"]) for tx in transactions if tx["kind"] == "BOE"), ZERO)
            allot_qty = sum((Decimal(tx["outstanding_qty"]) for tx in transactions if tx["kind"] == "ALLOTMENT"), ZERO)
            planned_qty += quantity
            planned_cif += cif
            child_rows.append({
                "item_name_id": child.pk,
                **({"child_membership_id": key} if scope else {}),
                "plan_ids": [plan.pk for plan in allocations],
                "planning_review": any((plan.allocation_provenance or {}).get("item_name_review") for plan in allocations),
                "name": child.name,
                "is_active": active,
                "planned_qty": str(quantity),
                "planned_cif": str(cif),
                "allotted_qty": str(allot_qty),
                "allotted_cif": str(sum((Decimal(tx["outstanding_cif"]) for tx in transactions if tx["kind"] == "ALLOTMENT"), ZERO)),
                "boe_qty": str(boe_qty),
                "boe_cif": str(boe_cif),
                "remaining_planned_qty": str(quantity - allot_qty - boe_qty),
                "unplanned_debit": quantity <= ZERO and any(tx["kind"] == "BOE" for tx in transactions),
                "transactions": transactions,
            })

        legacy_qty = sum((plan.planned_quantity for plan in other_plans), ZERO)
        legacy_cif = sum((plan.planned_cif_fc for plan in other_plans), ZERO)
        boe_qty, boe_cif = _totals(usage[item.pk]["boes"])
        allot_qty = sum((row.contributed_qty or ZERO for row in allotments_by_item[item.pk]), ZERO)
        allot_cif = sum((row.contributed or ZERO for row in allotments_by_item[item.pk]), ZERO)
        groups[item.pk] = {
            "import_item_id": item.pk,
            "serial_number": item.serial_number,
            "parent_item_name_id": parent.pk,
            "parent_name": parent.name,
            **({"norm": scope.norm.norm_class, "norm_parent_id": scope.pk} if scope else {}),
            "hsn": item.hs_code.hs_code if item.hs_code_id else "",
            "mapping_status": "confirmed" if scope else "existing",
            "reconciliation_status": "review" if (
                unresolved or remaining_quantities[item.pk] < ZERO or planned_qty + legacy_qty > item.quantity
                or any(row["planning_review"] or row["unplanned_debit"]
                       or Decimal(row["remaining_planned_qty"]) < ZERO for row in child_rows)
            ) else "reconciled",
            "unit": item.unit,
            "entitlement_qty": str(item.quantity),
            "entitlement_cif": str(item.cif_fc),
            "child_planned_qty": str(planned_qty),
            "child_planned_cif": str(planned_cif),
            "legacy_planned_qty": str(legacy_qty),
            "legacy_planned_cif": str(legacy_cif),
            "boe_qty": str(boe_qty),
            "boe_cif": str(boe_cif),
            "allotted_qty": str(allot_qty),
            "allotted_cif": str(allot_cif),
            "remaining_qty": str(remaining_quantities[item.pk]),
            "available_item_cif": str(available_cif[item.pk]) if item.pk in available_cif else None,
            "unallocated_qty": str(item.quantity - planned_qty - legacy_qty),
            "children": child_rows,
            "unattributed_transactions": unresolved,
        }
    return groups, exceptions
