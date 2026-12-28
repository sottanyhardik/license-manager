"""Confirmation-row writes extracted from the planning-group view (no logic change)."""
from apps.license.models import PlanningGroupConfirmation


def create_confirmation(**fields):
    return PlanningGroupConfirmation.objects.create(**fields)


def save_confirmation_result(confirmation, response_payload, plan_line_ids):
    confirmation.response_payload = response_payload
    confirmation.plan_line_ids = plan_line_ids
    confirmation.save(update_fields=["response_payload", "plan_line_ids", "modified_on"])
