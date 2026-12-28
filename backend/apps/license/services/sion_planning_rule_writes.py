"""Plain-model writes extracted from the SION planning rule views (no logic change)."""
from apps.license.models import SionPlanningAction, SionPlanningProfile


def create_activity_log(**fields):
    from apps.core.models import ActivityLog
    return ActivityLog.objects.create(**fields)


def create_profile(**fields):
    return SionPlanningProfile.objects.create(**fields)


def create_action(**fields):
    return SionPlanningAction.objects.create(**fields)


def replace_unit_value_rows(rule, rows):
    rule.unit_value_rows.all().delete()
    for row_data in rows:
        rule.unit_value_rows.create(**row_data)


def save_action_config(action, config):
    action.config = config
    action.is_active = True
    action.save(update_fields=("config", "is_active", "modified_on"))


def activate_profile(profile):
    profile.is_active = True
    profile.save(update_fields=("is_active", "modified_on"))
