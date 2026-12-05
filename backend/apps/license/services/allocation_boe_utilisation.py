from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.cache_utils import invalidate_item_pivot_on_commit
from apps.core.constants import DEBIT, DEC_0, DEC_000
from apps.license.models import AllocationDetail, AllocationDetailBoeUtilisation, LicenseItemPlan
from apps.license.services.plan_enforcement import plan_line_status_for


def _source_plans(row, previous):
    plans = LicenseItemPlan.objects.select_for_update(of=("self",)).filter(
        import_item_id=row.sr_number_id,
        allocation_provenance__strategy="UNIVERSAL_ALLOCATION",
        allocation_provenance__has_key="allocation_detail_id",
        is_active=True,
        is_deleted=False,
        is_cancelled=False,
    )
    if previous:
        plans = plans.filter(pk=previous.plan_line_id)
    return list(plans.order_by("id"))


def _check_relationships(row, plan, detail):
    run = detail.run
    if run.is_simulation or run.status != "COMPLETED" or not run.configuration.published_at:
        raise ValidationError("The BOE requires a completed allocation from a published configuration.")
    if run.license_id != row.sr_number.license_id or plan.license_id != run.license_id:
        raise ValidationError("BOE row licence does not match the allocation run licence.")
    if run.configuration.sion_id != run.sion_id:
        raise ValidationError("Allocation run norm does not match its published configuration.")
    if run.sion_id and row.sr_number.confirmed_norm_parent_id and row.sr_number.confirmed_norm_parent.norm_id != run.sion_id:
        raise ValidationError("The original import item is confirmed for a different SION norm.")
    if detail.source_import_item_id != row.sr_number_id:
        raise ValidationError("BOE row source item does not match the allocation detail source item.")
    if detail.target_item_id != plan.item_name_id or (
        row.bill_of_entry.planning_target_item_id
        and row.bill_of_entry.planning_target_item_id != detail.target_item_id
    ):
        raise ValidationError("The BOE and plan line must match the allocation detail target.")


def _record_previous_snapshot(link, action):
    return {
        **link.metadata,
        "history": [
            *link.metadata.get("history", []),
            {
                "action": action,
                "recorded_at": timezone.now().isoformat(),
                "boe_id": link.metadata.get("boe_id"),
                "quantity": str(link.utilised_quantity),
                "cif": str(link.utilised_cif),
            },
        ],
    }


def _check_plan_ceiling(plan):
    status = plan_line_status_for(plan)
    if status["used_quantity"] > status["original_quantity"] or status["used_cif_fc"] > status["original_cif_fc"]:
        raise ValidationError("BOE utilisation plus outstanding allotment exceeds the committed allocation plan balance.")


@transaction.atomic
def bind_row_details_to_committed_allocation(row_details):
    """Link the approved BOE debit to its exact committed plan and detail."""
    row = type(row_details).objects.select_for_update(of=("self",)).select_related(
        "bill_of_entry", "sr_number",
    ).get(pk=row_details.pk)
    previous = AllocationDetailBoeUtilisation.objects.filter(boe_item_snapshot_id=row.pk).first()
    if previous and previous.source_import_item_id != row.sr_number_id:
        raise ValidationError("The BOE debit must retain its original import item.")
    if row.transaction_type != DEBIT:
        clear_boe_utilisation(row.pk, reason="REVERSED")
        return None
    if not row.bill_of_entry_id or (row.is_frozen and not previous):
        return None

    plans = _source_plans(row, previous)
    target_id = row.bill_of_entry.planning_target_item_id
    matching_plans = [plan for plan in plans if not target_id or plan.item_name_id == target_id]
    if not matching_plans:
        if plans or previous:
            raise ValidationError("The BOE target has no matching committed plan for this import item.")
        return None
    if len(matching_plans) != 1:
        raise ValidationError("Multiple committed plan lines match this BOE row. Select a planning target item.")

    plan = matching_plans[0]
    detail = AllocationDetail.objects.select_for_update(of=("self",)).select_related(
        "run__configuration",
    ).filter(pk=plan.allocation_provenance["allocation_detail_id"]).first()
    if not detail or (previous and previous.allocation_detail_id != detail.pk):
        raise ValidationError("The committed allocation detail for this BOE plan line is unavailable.")
    _check_relationships(row, plan, detail)

    used = detail.boe_utilisations.filter(
        boe_item__transaction_type=DEBIT,
    ).exclude(boe_item_snapshot_id=row.pk).aggregate(
        qty=Sum("boe_item__qty"), cif=Sum("boe_item__cif_fc"),
    )
    if (used["qty"] or DEC_000) + row.qty > detail.quantity:
        raise ValidationError("BOE utilisation exceeds committed allocation detail quantity.")
    if (used["cif"] or DEC_0) + row.cif_fc > detail.cif:
        raise ValidationError("BOE utilisation exceeds committed allocation detail CIF.")

    utilisation = previous or AllocationDetailBoeUtilisation(
        allocation_detail=detail,
        boe_item_snapshot_id=row.pk,
        plan_line=plan,
        source_import_item_id=row.sr_number_id,
        target_item_id=detail.target_item_id,
    )
    changed = not previous or previous.boe_item_id != row.pk or (
        previous.utilised_quantity != row.qty
        or previous.utilised_cif != row.cif_fc
        or previous.metadata.get("boe_id") != row.bill_of_entry_id
    )
    if changed:
        if previous:
            utilisation.metadata = _record_previous_snapshot(previous, "REPROCESSED")
        utilisation.boe_item = row
        utilisation.utilised_quantity = row.qty
        utilisation.utilised_cif = row.cif_fc
        utilisation.metadata = {
            **utilisation.metadata,
            "allocation_run_id": detail.run_id,
            "allocation_run_uid": str(detail.run.uid),
            "allocation_configuration_id": detail.run.configuration_id,
            "allocation_configuration_version": detail.run.configuration_version,
            "original_boe_id": utilisation.metadata.get("original_boe_id", row.bill_of_entry_id),
            "boe_id": row.bill_of_entry_id,
        }
        utilisation.metadata.pop("released_reason", None)
        utilisation.full_clean()
        utilisation.save()
        invalidate_item_pivot_on_commit()
    _check_plan_ceiling(plan)
    if detail.boe_item_id is None:
        detail.boe_item_id = row.pk
        detail.save(update_fields=["boe_item_id", "modified_on"])
    return utilisation


@transaction.atomic
def sync_boe_allocation_utilisations(boe_id: int, *, bound_only=False) -> list[AllocationDetailBoeUtilisation]:
    from apps.bill_of_entry.models import RowDetails

    linked = []
    rows = RowDetails.objects.filter(bill_of_entry_id=boe_id)
    if bound_only:
        rows = rows.filter(allocation_detail_utilisations__isnull=False)
    for row in rows.order_by("sr_number_id", "pk"):
        utilisation = bind_row_details_to_committed_allocation(row)
        if utilisation is not None:
            linked.append(utilisation)
    return linked


def revalidate_bound_boe_rows(row_ids) -> None:
    from apps.bill_of_entry.models import RowDetails

    rows = RowDetails.objects.filter(pk__in=row_ids, allocation_detail_utilisations__isnull=False)
    for row in rows.order_by("sr_number_id", "pk"):
        bind_row_details_to_committed_allocation(row)


@transaction.atomic
def clear_boe_utilisation(row_details_id: int, *, reason: str = "DELETED") -> None:
    link = AllocationDetailBoeUtilisation.objects.filter(boe_item_snapshot_id=row_details_id).first()
    if not link:
        return
    plan = LicenseItemPlan.objects.select_for_update().get(pk=link.plan_line_id)
    detail = AllocationDetail.objects.select_for_update().get(pk=link.allocation_detail_id)
    link.boe_item_id = None
    if link.metadata.get("released_reason") != reason:
        link.metadata = {**_record_previous_snapshot(link, reason), "released_reason": reason}
    link.save(update_fields=["boe_item", "metadata", "modified_on"])
    if detail.boe_item_id in {None, row_details_id}:
        replacement_id = detail.boe_utilisations.filter(
            boe_item__transaction_type=DEBIT,
        ).order_by("boe_item_id").values_list("boe_item_id", flat=True).first()
        detail.boe_item_id = replacement_id
        detail.save(update_fields=["boe_item_id", "modified_on"])
    _check_plan_ceiling(plan)
    invalidate_item_pivot_on_commit()
