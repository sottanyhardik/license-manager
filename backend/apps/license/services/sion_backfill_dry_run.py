"""Read-only historical SION backfill dry-run report.

This service answers one review question without touching a licence plan: for
every eligible licence under a SION, what does the saved database configuration
propose relative to the current active plan, and which BOE/allotment
reconciliation exceptions must a human review first?

It deliberately delegates the proposal to
``SionPlanningExecutionService.plan_sion(persist=False)`` so preview and
execution always share the same rule, priority and ceiling mechanics.  No
model rows are created, updated or deleted here; every reconciliation call is
presentation-only.
"""
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json

from django.db.models import Q
from django.utils import timezone

from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseItemPlan,
    SionPlanningProfile, SionPlanningRule,
)
from apps.license.services.canonical_planning_service import quantize_cif, quantize_qty
from apps.license.services.planning_item_groups import manual_norm_planning_license_ids
from apps.license.services.planning_usage_reconciliation import (
    aggregate_license_usage, reconcile_license_plans,
)
from apps.license.services.sion_planning_execution import SionPlanningExecutionService


ZERO = Decimal("0")


def _decimal(value) -> Decimal:
    if value is None or value == "":
        return ZERO
    return Decimal(str(value))


def _qty(value) -> str:
    return str(quantize_qty(_decimal(value)))


def _money(value) -> str:
    return str(quantize_cif(_decimal(value)))


def _json_safe(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return value


def _configuration_report(sion) -> dict:
    """Describe the exact active configuration a dry run would execute."""
    all_rules = list(
        SionPlanningRule.objects.filter(sion=sion)
        .select_related("import_item")
        .order_by("priority", "-version", "-pk")
    )
    active_rows = [rule for rule in all_rules if rule.is_active]
    selected = {}
    ignored_duplicates = []
    for rule in active_rows:
        if rule.stable_key:
            if rule.stable_key in selected:
                ignored_duplicates.append(rule)
                continue
            selected[rule.stable_key] = rule
        else:
            selected[f"pk:{rule.pk}"] = rule
    resolved_rules = sorted(selected.values(), key=lambda rule: (rule.priority, rule.pk))

    profile = list(
        SionPlanningProfile.objects.filter(sion=sion)
        .prefetch_related("actions")
        .order_by("-is_active", "-version", "-pk")
    )
    selected_profile = profile[0] if profile else None
    active_actions = (
        list(selected_profile.actions.filter(is_active=True).order_by("priority", "pk"))
        if selected_profile is not None else []
    )
    profile_report = None
    if selected_profile is not None:
        profile_report = {
            "id": selected_profile.pk,
            "stable_key": selected_profile.stable_key,
            "version": selected_profile.version,
            "is_active": selected_profile.is_active,
            "strategy_type": selected_profile.strategy_type,
            "action_count": len(active_actions),
            "actions": [{
                "id": action.pk,
                "stable_key": action.stable_key,
                "action_type": action.action_type,
                "priority": action.priority,
                "version": action.version,
                "config": _json_safe(action.config),
            } for action in active_actions],
        }

    fingerprint_payload = {
        "rules": [
            [rule.pk, rule.version, rule.priority, rule.stable_key or ""]
            for rule in resolved_rules
        ],
        "profile": None if selected_profile is None else {
            "id": selected_profile.pk,
            "version": selected_profile.version,
            "actions": [
                [action.pk, action.version, action.priority, action.stable_key]
                for action in active_actions
            ],
        },
    }
    fingerprint = sha256(
        json.dumps(fingerprint_payload, sort_keys=True).encode("utf-8")
    ).hexdigest()

    return {
        "config_fingerprint": fingerprint,
        "active_rule_rows": len(active_rows),
        "resolved_active_rule_count": len(resolved_rules),
        "historical_rule_rows": len(all_rules) - len(active_rows),
        "resolved_active_rules": [{
            "id": rule.pk,
            "name": rule.name,
            "stable_key": rule.stable_key,
            "version": rule.version,
            "priority": rule.priority,
            "rule_type": rule.rule_type,
            "strategy": rule.strategy,
            "execution_output": rule.execution_output,
            "expression": rule.expression,
            "unit": rule.unit,
            "max_unit_price": _money(rule.max_unit_price),
            "percentage_constraint": (
                None if rule.percentage_constraint is None else str(rule.percentage_constraint)
            ),
            "cif_restriction_percentage": (
                None if rule.cif_restriction_percentage is None
                else str(rule.cif_restriction_percentage)
            ),
            "rule_group_id": rule.rule_group_id,
            "import_item_id": rule.import_item_id,
            "import_item_name": (
                rule.import_item.name if rule.import_item_id else None
            ),
            "is_active": rule.is_active,
        } for rule in resolved_rules],
        "ignored_duplicate_active_rules": [{
            "id": rule.pk,
            "stable_key": rule.stable_key,
            "version": rule.version,
            "priority": rule.priority,
        } for rule in ignored_duplicates],
        "profile": profile_report,
    }


def _eligible_license_queryset(sion, *, license_ids=None, company_id=None):
    today = timezone.localdate()
    queryset = LicenseDetailsModel.objects.filter(
        export_license__norm_class=sion,
    ).filter(
        Q(flags__is_active=True) | Q(license_expiry_date__lt=today),
    )
    if license_ids:
        queryset = queryset.filter(pk__in=license_ids)
    if company_id is not None:
        queryset = queryset.filter(exporter_id=company_id)
    return queryset.distinct()


def _active_plan_lines(plans) -> list:
    return [{
        "plan_id": plan.pk,
        "import_item_id": plan.import_item_id,
        "serial_number": (
            plan.import_item.serial_number if plan.import_item_id else None
        ),
        "item_name_id": plan.item_name_id,
        "item_name": plan.item_name.name if plan.item_name_id else None,
        "planned_quantity": _qty(plan.planned_quantity),
        "unit_price": _money(plan.unit_price),
        "planned_cif_fc": _money(plan.planned_cif_fc),
        "remaining_quantity": (
            None if plan.remaining_quantity is None else _qty(plan.remaining_quantity)
        ),
        "remaining_cif_fc": (
            None if plan.remaining_cif_fc is None else _money(plan.remaining_cif_fc)
        ),
        "note": plan.note or "",
        "planning_rule_id": plan.planning_rule_id,
        "planning_rule_version": plan.planning_rule_version,
        "planning_rule_priority": plan.planning_rule_priority,
        "planning_group_id": plan.planning_group_id,
        "allocation_provenance": _json_safe(plan.allocation_provenance or {}),
    } for plan in plans]


def _active_plan_summary(plans) -> dict:
    lines = _active_plan_lines(plans)
    total_quantity = sum(
        (quantize_qty(_decimal(plan.planned_quantity)) for plan in plans), ZERO,
    )
    total_cif = sum((quantize_cif(_decimal(plan.planned_cif_fc)) for plan in plans), ZERO)
    return {
        "line_count": len(lines),
        "item_count": len({plan.import_item_id for plan in plans}),
        "total_quantity": _qty(total_quantity),
        "total_cif": _money(total_cif),
        "lines": lines,
    }


def _proposed_plan_summary(raw) -> dict:
    matched_serials = {
        item["import_item_id"]: item.get("serial_number")
        for item in raw.get("items", ())
    }
    lines = []
    total_quantity = ZERO
    total_cif = ZERO
    for line in raw.get("lines", ()):
        quantity = quantize_qty(_decimal(line.get("requested_quantity")))
        price = quantize_cif(_decimal(line.get("unit_price")))
        cif = quantize_cif(quantity * price)
        total_quantity += quantity
        total_cif += cif
        lines.append({
            "import_item_id": line.get("import_item_id"),
            "serial_number": matched_serials.get(line.get("import_item_id")),
            "item_name_id": line.get("item_name_id"),
            "planned_quantity": _qty(quantity),
            "unit_price": _money(price),
            "planned_cif_fc": _money(cif),
            "note": line.get("note") or "",
            "planning_rule_id": line.get("planning_rule_id"),
            "planning_rule_version": line.get("planning_rule_version"),
            "planning_rule_priority": line.get("planning_rule_priority"),
            "allocation_provenance": _json_safe(line.get("allocation_provenance") or {}),
        })
    return {
        "line_count": len(lines),
        "item_count": len({line["import_item_id"] for line in lines}),
        "total_quantity": _qty(total_quantity),
        "total_cif": _money(total_cif),
        "lines": lines,
    }


def _reconciliation_snapshot(license_id, plans) -> dict:
    """Project active plans through the canonical read-only reconciliation."""
    reconciliation = reconcile_license_plans(license_id)
    usage = aggregate_license_usage(license_id)
    positions = reconciliation["plans"]

    actual_boe_cif = sum(
        (bucket["boe_used_cif"] for bucket in usage["mapped"].values()), ZERO,
    )
    actual_allotment_cif = sum(
        (bucket["unlinked_allotment_cif"] for bucket in usage["mapped"].values()), ZERO,
    )
    actual_boe_cif += sum((
        _decimal(row["cif_fc"]) for row in usage["unmapped_usage"]
        if row["source"] == "BOE"
    ), ZERO)
    actual_allotment_cif += sum((
        _decimal(row["cif_fc"]) for row in usage["unmapped_usage"]
        if row["source"] == "ALLOTMENT"
    ), ZERO)
    gross_export_cif = sum((
        _decimal(value) for value in LicenseExportItemModel.objects.filter(
            license_id=license_id,
        ).values_list("cif_fc", flat=True)
    ), ZERO)
    actual_total_cif = actual_boe_cif + actual_allotment_cif
    actual_balance_cif = max(gross_export_cif - actual_total_cif, ZERO)

    status_counts = Counter()
    adjustments = []
    adjusted_planned_cif = ZERO
    reconciled_planned_cif = ZERO
    remaining_quantity = ZERO
    remaining_cif = ZERO
    effective_remaining_quantity = ZERO
    effective_remaining_cif = ZERO
    excess_quantity = ZERO
    excess_cif = ZERO
    for plan in plans:
        position = positions.get(plan.pk)
        if position is None:
            continue
        persisted_cif = quantize_cif(_decimal(plan.planned_cif_fc))
        adjusted_cif = quantize_cif(
            _decimal(position.get("adjusted_planned_cif", persisted_cif))
        )
        reconciled_cif = quantize_cif(
            _decimal(position.get("reconciled_planned_cif", persisted_cif))
        )
        adjusted_planned_cif += adjusted_cif
        reconciled_planned_cif += reconciled_cif
        remaining_quantity += _decimal(position.get("remaining_quantity"))
        remaining_cif += _decimal(position.get("remaining_cif"))
        effective_remaining_quantity += _decimal(
            position.get("effective_remaining_quantity", position.get("remaining_quantity"))
        )
        effective_remaining_cif += _decimal(
            position.get("effective_remaining_cif", position.get("remaining_cif"))
        )
        excess_quantity += _decimal(position.get("excess_quantity"))
        excess_cif += _decimal(position.get("excess_cif"))
        status_counts[position.get("reconciliation_status", "UNKNOWN")] += 1
        if adjusted_cif != persisted_cif:
            adjustments.append({
                "plan_id": plan.pk,
                "planned_cif_fc": _money(persisted_cif),
                "adjusted_planned_cif": _money(adjusted_cif),
                "cif_cap_adjustment": _money(adjusted_cif - persisted_cif),
                "reconciled_planned_cif": _money(reconciled_cif),
                "reconciliation_status": position.get("reconciliation_status"),
            })

    unmapped_usage = usage["unmapped_usage"]
    unmapped_usage_cif = sum(
        (_decimal(row["cif_fc"]) for row in unmapped_usage), ZERO,
    )
    unmapped_by_source = Counter(row["source"] for row in unmapped_usage)
    return {
        "plan_count": len(positions),
        "raw_balance_cif": _money(reconciliation["raw_balance_cif"]),
        "effective_balance_cif": _money(reconciliation["effective_balance_cif"]),
        "manual_opening_cif": _money(reconciliation["manual_opening_cif"]),
        "operational_snapshot_inconsistent": reconciliation["operational_snapshot_inconsistent"],
        "adjusted_planned_cif": _money(adjusted_planned_cif),
        "reconciled_planned_cif": _money(reconciled_planned_cif),
        "remaining_quantity": _qty(remaining_quantity),
        "remaining_cif": _money(remaining_cif),
        "effective_remaining_quantity": _qty(effective_remaining_quantity),
        "effective_remaining_cif": _money(effective_remaining_cif),
        "excess_quantity": _qty(excess_quantity),
        "excess_cif": _money(excess_cif),
        "status_counts": dict(sorted(status_counts.items())),
        "adjustments": adjustments,
        "gross_export_cif": _money(gross_export_cif),
        "actual_boe_cif": _money(actual_boe_cif),
        "actual_allotment_cif": _money(actual_allotment_cif),
        "actual_total_cif": _money(actual_total_cif),
        "actual_balance_cif": _money(actual_balance_cif),
        "unmapped_usage_count": len(unmapped_usage),
        "unmapped_usage_cif": _money(unmapped_usage_cif),
        "unmapped_usage_by_source": dict(sorted(unmapped_by_source.items())),
    }


def _add_exception(exceptions, code, detail=""):
    exceptions.append({"code": code, "detail": detail})


def _reconciliation_exception_list(reconciliation) -> list:
    exceptions = []
    if reconciliation is None:
        return exceptions
    if reconciliation["adjustments"]:
        _add_exception(
            exceptions, "RECONCILED_CIF_DIFFERS_FROM_PERSISTED",
            "Persisted active plan CIF differs from operational reconciliation projection.",
        )
    if reconciliation["status_counts"].get("MANUAL_PLANNING_REQUIRED"):
        _add_exception(
            exceptions, "MANUAL_PLANNING_REVIEW_REQUIRED",
            "One or more active plan lines require manual review.",
        )
    if (
        _decimal(reconciliation["excess_quantity"]) > ZERO
        or _decimal(reconciliation["excess_cif"]) > ZERO
    ):
        _add_exception(
            exceptions, "ACTUAL_USAGE_EXCEEDS_PLAN",
            "BOE/allotment actuals exceed theoretical plan quantities or CIF.",
        )
    if reconciliation["unmapped_usage_count"]:
        _add_exception(
            exceptions, "UNMAPPED_ACTUAL_USAGE",
            "BOE or unlinked allotment usage has no canonical planning target.",
        )
    if reconciliation["operational_snapshot_inconsistent"]:
        _add_exception(
            exceptions, "OPERATIONAL_SNAPSHOT_INCONSISTENT",
            "Active plans carry multiple opening operational CIF snapshots.",
        )
    return exceptions


def _license_exception_codes(row, current_plan, proposed_plan, reconciliation) -> list:
    exceptions = []
    status = row.get("status")
    change_status = row.get("change_status")
    if status == "SKIPPED_MANUAL_NORM_PLANNING" or change_status == "SKIPPED":
        _add_exception(
            exceptions,
            status if status and status.startswith("SKIPPED") else "SKIPPED",
            "Planner skipped this licence; existing plan rows are preserved.",
        )
    if row.get("has_shortage") or change_status == "SHORTAGE":
        _add_exception(
            exceptions, "SHORTAGE",
            "Matched entitlement cannot be planned under the active ceiling.",
        )
    if row.get("balance_cif_ignored_by_tolerance"):
        _add_exception(
            exceptions, "BALANCE_CIF_IGNORED_BY_TOLERANCE",
            "Live financial balance differs from effective planning balance.",
        )
    if _decimal(row.get("new_plan_cif_ceiling")) <= ZERO and row.get("matched_item_count"):
        _add_exception(
            exceptions, "ZERO_NEW_PLAN_CEILING",
            "No operational CIF ceiling remains for new plan lines.",
        )
    if (
        current_plan["line_count"] and not proposed_plan["line_count"]
        and change_status not in {"NO_CHANGE", "SKIPPED"}
    ):
        _add_exception(
            exceptions, "PROPOSED_EMPTY_REPLACES_EXISTING_PLAN",
            "Existing active plan lines would be replaced by an empty proposal.",
        )
    exceptions.extend(_reconciliation_exception_list(reconciliation))
    return exceptions


class SionBackfillDryRunService:
    """Build a complete read-only before/after report for one SION."""

    @classmethod
    def build_report(
        cls, sion, *, license_ids=None, company_id=None, include_unchanged=True,
    ) -> dict:
        configuration = _configuration_report(sion)
        preview = SionPlanningExecutionService.plan_sion(
            sion,
            license_ids=license_ids,
            company_id=company_id,
            persist=False,
            mode="ALL",
        )

        eligible_ids = set(
            _eligible_license_queryset(
                sion, license_ids=license_ids, company_id=company_id,
            ).values_list("pk", flat=True)
        )
        matched_rows = list(preview.get("licenses", ()))
        matched_ids = {row["license_id"] for row in matched_rows}
        reported_unmatched = [
            row for row in preview.get("excluded_licenses", ())
            if row["license_id"] not in matched_ids
        ]
        reported_unmatched_ids = {row["license_id"] for row in reported_unmatched}
        unreported_ids = eligible_ids - matched_ids - reported_unmatched_ids
        manual_ids = (
            manual_norm_planning_license_ids(unreported_ids) if unreported_ids else set()
        )

        all_plan_ids = eligible_ids
        plans_by_license = defaultdict(list)
        if all_plan_ids:
            for plan in (
                LicenseItemPlan.objects.filter(
                    license_id__in=all_plan_ids,
                    is_active=True,
                    is_deleted=False,
                    is_cancelled=False,
                )
                .select_related("import_item", "item_name")
                .order_by("planning_rule_priority", "import_item_id", "pk")
            ):
                plans_by_license[plan.license_id].append(plan)

        all_reported_ids = matched_ids | reported_unmatched_ids | unreported_ids
        license_meta = {
            row["pk"]: row
            for row in LicenseDetailsModel.objects.filter(pk__in=all_reported_ids).values(
                "pk", "license_number", "exporter_id", "license_date",
                "license_expiry_date",
            )
        }

        licenses = []
        affected_licenses = []
        all_exceptions = []
        total_current_quantity = ZERO
        total_current_cif = ZERO
        total_proposed_quantity = ZERO
        total_proposed_cif = ZERO

        for row in sorted(matched_rows, key=lambda item: (
            {"CHANGE": 0, "NEW": 1, "SHORTAGE": 2, "NO_CHANGE": 3, "SKIPPED": 4}.get(
                item.get("change_status"), 5,
            ),
            item["license_id"],
        )):
            license_id = row["license_id"]
            license_obj = license_meta.get(license_id)
            plans = plans_by_license.get(license_id, [])
            current_plan = _active_plan_summary(plans)
            proposed_plan = _proposed_plan_summary(row)
            reconciliation = _reconciliation_snapshot(license_id, plans)
            exceptions = _license_exception_codes(
                row, current_plan, proposed_plan, reconciliation,
            )
            current_quantity = _decimal(current_plan["total_quantity"])
            current_cif = _decimal(current_plan["total_cif"])
            proposed_quantity = _decimal(proposed_plan["total_quantity"])
            proposed_cif = _decimal(proposed_plan["total_cif"])
            total_current_quantity += current_quantity
            total_current_cif += current_cif
            total_proposed_quantity += proposed_quantity
            total_proposed_cif += proposed_cif
            expiry = (
                license_obj["license_expiry_date"]
                if license_obj and license_obj["license_expiry_date"] else None
            )
            entry = {
                "license_id": license_id,
                "license_number": (
                    license_obj["license_number"]
                    if license_obj else row.get("license_number")
                ),
                "exporter_id": license_obj["exporter_id"] if license_obj else None,
                "license_expiry_date": expiry.isoformat() if expiry else None,
                "change_status": row.get("change_status"),
                "status": row.get("status"),
                "has_shortage": bool(row.get("has_shortage")),
                "matched_item_count": row.get("matched_item_count"),
                "matched_rule_count": row.get("matched_rule_count"),
                "matched_rule_priorities": row.get("matched_rule_priorities", []),
                "raw_balance_cif": _money(row.get("raw_balance_cif")),
                "effective_balance_cif": _money(row.get("effective_balance_cif")),
                "opening_operational_cif": _money(row.get("opening_operational_cif")),
                "actual_debited_cif": _money(row.get("actual_debited_cif")),
                "new_plan_cif_ceiling": _money(row.get("new_plan_cif_ceiling")),
                "planning_cif_ceiling": _money(row.get("planning_cif_ceiling")),
                "remaining_planning_cif": _money(row.get("remaining_planning_cif")),
                "remaining_operational_cif": _money(row.get("remaining_operational_cif")),
                "balance_cif_ignored_by_tolerance": bool(
                    row.get("balance_cif_ignored_by_tolerance")
                ),
                "current_plan": current_plan,
                "proposed_plan": proposed_plan,
                "delta": {
                    "line_count": proposed_plan["line_count"] - current_plan["line_count"],
                    "item_count": proposed_plan["item_count"] - current_plan["item_count"],
                    "planned_quantity": _qty(proposed_quantity - current_quantity),
                    "planned_cif": _money(proposed_cif - current_cif),
                },
                "matched_items": _json_safe(row.get("items", [])),
                "reconciliation": reconciliation,
                "exceptions": exceptions,
            }
            all_exceptions.extend({
                "license_id": license_id,
                "license_number": entry["license_number"],
                **exception,
            } for exception in exceptions)
            should_include = (
                include_unchanged
                or entry["change_status"] != "NO_CHANGE"
                or bool(exceptions)
            )
            if should_include:
                licenses.append(entry)
            if entry["change_status"] != "NO_CHANGE" or exceptions:
                affected_licenses.append({
                    "license_id": license_id,
                    "license_number": entry["license_number"],
                    "change_status": entry["change_status"],
                    "exception_codes": [exception["code"] for exception in exceptions],
                    "kind": "MATCHED_LICENSE",
                })

        unmatched_licenses = []
        for unmatched in sorted(
            reported_unmatched, key=lambda item: item["license_id"],
        ):
            unmatched_licenses.append({
                "license_id": unmatched["license_id"],
                "license_number": unmatched.get("license_number"),
                "status": "SKIPPED_NO_MATCH",
                "reason": "Active saved rules matched no import item on this licence.",
                "source": "preview_excluded",
            })
        for license_id in sorted(unreported_ids):
            license_obj = license_meta.get(license_id)
            status = (
                "SKIPPED_MANUAL_NORM_PLANNING"
                if license_id in manual_ids else "UNACCOUNTED_ELIGIBLE_LICENSE"
            )
            unmatched_licenses.append({
                "license_id": license_id,
                "license_number": (
                    license_obj["license_number"] if license_obj else None
                ),
                "status": status,
                "reason": (
                    "Licence uses manual norm planning and is preserved untouched."
                    if status == "SKIPPED_MANUAL_NORM_PLANNING"
                    else "Eligible licence was not present in the preview result."
                ),
                "source": "eligible_universe_reconciliation",
            })

        global_exceptions = []
        if configuration["ignored_duplicate_active_rules"]:
            _add_exception(
                global_exceptions, "DUPLICATE_ACTIVE_RULE_VERSIONS",
                "Multiple active revisions share a stable key; only the newest active row is planned.",
            )
        if len(eligible_ids) != preview.get("eligible_licenses"):
            _add_exception(
                global_exceptions, "ELIGIBLE_UNIVERSE_MISMATCH",
                f"Preview eligible={preview.get('eligible_licenses')} "
                f"dry-run eligible={len(eligible_ids)}.",
            )

        for index, unmatched in enumerate(unmatched_licenses):
            license_id = unmatched["license_id"]
            license_obj = license_meta.get(license_id)
            plans = plans_by_license.get(license_id, [])
            current_plan = _active_plan_summary(plans)
            reconciliation = _reconciliation_snapshot(license_id, plans)
            current_quantity = _decimal(current_plan["total_quantity"])
            current_cif = _decimal(current_plan["total_cif"])
            total_current_quantity += current_quantity
            total_current_cif += current_cif
            total_proposed_quantity += current_quantity
            total_proposed_cif += current_cif
            exceptions = [{
                "code": unmatched["status"],
                "detail": unmatched["reason"],
            }]
            if plans:
                exceptions.append({
                    "code": "UNMATCHED_LICENSE_RETAINS_ACTIVE_PLANS",
                    "detail": "No new match was produced; existing active plan lines remain unchanged.",
                })
            exceptions.extend(_reconciliation_exception_list(reconciliation))
            entry = {
                **unmatched,
                "exporter_id": license_obj["exporter_id"] if license_obj else None,
                "license_expiry_date": (
                    license_obj["license_expiry_date"].isoformat()
                    if license_obj and license_obj["license_expiry_date"] else None
                ),
                "current_plan": current_plan,
                "projected_plan": {
                    "line_count": current_plan["line_count"],
                    "item_count": current_plan["item_count"],
                    "total_quantity": current_plan["total_quantity"],
                    "total_cif": current_plan["total_cif"],
                    "lines": current_plan["lines"],
                },
                "reconciliation": reconciliation,
                "exceptions": exceptions,
            }
            unmatched_licenses[index] = entry
            all_exceptions.extend({
                "license_id": license_id,
                "license_number": entry["license_number"],
                **exception,
            } for exception in exceptions)
            affected_licenses.append({
                "license_id": license_id,
                "license_number": entry["license_number"],
                "change_status": "UNMATCHED",
                "exception_codes": [exception["code"] for exception in exceptions],
                "kind": "UNMATCHED_LICENSE",
            })

        change_counts = Counter(row.get("change_status") for row in matched_rows)
        exception_counts = Counter(exception["code"] for exception in all_exceptions)
        exception_counts.update(exception["code"] for exception in global_exceptions)
        current_quantity = quantize_qty(total_current_quantity)
        current_cif = quantize_cif(total_current_cif)
        proposed_quantity = quantize_qty(total_proposed_quantity)
        proposed_cif = quantize_cif(total_proposed_cif)
        return {
            "read_only": True,
            "mode": "ALL",
            "generated_at": timezone.now().isoformat(),
            "sion": {
                "id": sion.pk,
                "norm_class": sion.norm_class,
                "is_active": sion.is_active,
            },
            "configuration": configuration,
            "summary": {
                "eligible_licenses": len(eligible_ids),
                "matched_licenses": len(matched_rows),
                "unmatched_licenses": len(unmatched_licenses),
                "affected_licenses": len(affected_licenses),
                "licenses_new": change_counts.get("NEW", 0),
                "licenses_changed": change_counts.get("CHANGE", 0),
                "licenses_unchanged": change_counts.get("NO_CHANGE", 0),
                "licenses_shortage": change_counts.get("SHORTAGE", 0),
                "licenses_skipped": change_counts.get("SKIPPED", 0),
                "matched_items": preview.get("matched_items", 0),
                "current_plan_lines": sum(
                    len(plans) for plans in plans_by_license.values()
                ),
                "proposed_plan_lines": sum(
                    len(row.get("lines", ())) for row in matched_rows
                ),
                "current_planned_quantity": _qty(current_quantity),
                "current_planned_cif": _money(current_cif),
                "projected_planned_quantity": _qty(proposed_quantity),
                "projected_planned_cif": _money(proposed_cif),
                "planned_quantity_delta": _qty(proposed_quantity - current_quantity),
                "planned_cif_delta": _money(proposed_cif - current_cif),
                "exception_count": len(all_exceptions),
                "exception_counts": dict(sorted(exception_counts.items())),
                "manual_review_licenses": sum(
                    1 for exception in all_exceptions
                    if exception["code"] == "MANUAL_PLANNING_REVIEW_REQUIRED"
                ),
            },
            "affected_licenses": sorted(
                affected_licenses, key=lambda item: (item["kind"], item["license_id"]),
            ),
            "licenses": licenses,
            "unmatched_licenses": unmatched_licenses,
            "exceptions": all_exceptions,
            "global_exceptions": global_exceptions,
            "schema_proposal": {
                "storage": "EXISTING_MODELS_ONLY",
                "new_tables": 0,
                "new_columns": 0,
                "note": (
                    "Dry-run uses existing versioned rules, LicenseItemPlan "
                    "provenance, activity audit and canonical reconciliation."
                ),
            },
        }
