"""Development-only status of the Licence Import Item mapping registry (read-only; no schema, no writes)."""
from django.conf import settings
from django.db.models import Count

from apps.license.models import ImportItemDescriptionMapping, ImportItemMappingApproval
from apps.license.services.product_intelligence.item_name_mapping import counts


def dictionary_enabled() -> bool:
    return not settings.IS_PRODUCTION


def dictionary_stats() -> dict:
    by_status = dict(ImportItemDescriptionMapping.objects.values_list("status").annotate(n=Count("pk")))
    pending = counts()["import"]
    return {
        "confirmed_mappings": ImportItemMappingApproval.objects.filter(
            is_active=True, status=ImportItemMappingApproval.USER_APPROVED).count(),
        "manual_applied": by_status.get(ImportItemDescriptionMapping.APPLIED, 0),
        "auto_reused": by_status.get(ImportItemDescriptionMapping.AUTO, 0),
        "conflicts": by_status.get(ImportItemDescriptionMapping.CONFLICT, 0),
        "unmatched_records": pending["records"],
        "unmatched_descriptions": pending["descriptions"],
    }
