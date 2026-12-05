from django.db import models as dj_models, transaction
from django.db.models import Prefetch
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import CompanyPermission

from .master_view import MasterViewSet
from ..models import (
    CompanyModel,
    PortModel,
    HSCodeModel,
    HeadSIONNormsModel,
    SionNormClassModel,
    SIONExportModel,
    SIONImportModel,
    ProductDescriptionModel,
    UnitPriceModel,
    ItemNameModel,
    ItemHeadModel,
    ItemGroupModel,
    TransferLetterModel,
    ExchangeRateModel,
    PurchaseStatus,
    SchemeCode,
    NotificationNumber,
)
from ..serializers import (
    CompanySerializer,
    PortSerializer,
    HSCodeSerializer,
    HeadSIONNormsSerializer,
    SionNormClassNestedSerializer,
    SIONExportSerializer,
    SIONImportSerializer,
    ProductDescriptionSerializer,
    UnitPriceSerializer,
    ItemNameSerializer,
    ItemHeadSerializer,
    GroupSerializer,
    TransferLetterSerializer,
    ExchangeRateSerializer,
    PurchaseStatusSerializer,
    SchemeCodeSerializer,
    NotificationNumberSerializer,
)

# Base API prefix used to construct select endpoints (adjust if needed).
API_PREFIX = "/masters/"


def choose_label_field(related_model):
    """
    Pick a sensible display field for a related model.
    Preference order: name, title, label, display, id
    """
    candidates = ["name", "title", "label", "display", "id"]
    model_fields = {f.name for f in related_model._meta.get_fields()}
    for c in candidates:
        if c in model_fields:
            return c
    return "id"


def enhance_config_with_fk(model_cls, config=None):
    """
    Inspect model_cls for ForeignKey fields and populate config['field_meta']
    with select metadata for each FK. Also annotate nested_field_defs entries
    with fk_endpoint(s) & label_field when field names match.

    Accepts (via `config` dict) optional keys:
      - api_prefix: string override for base API prefix (defaults to module-level API_PREFIX)
      - fk_endpoint_overrides: { fk_name: endpoint_string | [endpoint_strings] }
      - label_field_overrides: { fk_name: label_field_string }
      - ignore_fk_names: iterable of fk names to ignore (defaults to {'created_by','modified_by'})

    Returns a shallow-copied config dict with 'field_meta' added/updated.
    """
    cfg = dict(config) if config is not None else {}
    field_meta = dict(cfg.get("field_meta", {}))
    nested_defs = dict(cfg.get("nested_field_defs", {}))

    # customizable options
    api_prefix = cfg.get("api_prefix", API_PREFIX)
    fk_overrides = cfg.get("fk_endpoint_overrides", {}) or {}
    label_overrides = cfg.get("label_field_overrides", {}) or {}
    ignore_fk_names = set(cfg.get("ignore_fk_names", {"created_by", "modified_by"}))

    def build_candidates_for_rel(rel_model):
        """
        Local wrapper so api_prefix in config is honored.
        """
        raw_name = getattr(rel_model._meta, "model_name", None) or getattr(rel_model._meta, "object_name",
                                                                           None) or rel_model.__name__
        raw_name = str(raw_name).lower()
        plural = raw_name if raw_name.endswith("s") else f"{raw_name}s"
        kebab = raw_name.replace("_", "-")
        kebab_plural = kebab if kebab.endswith("s") else f"{kebab}s"

        candidates = [
            f"{api_prefix}{raw_name}/",
            f"{api_prefix}{plural}/",
            f"{api_prefix}{kebab}/",
            f"{api_prefix}{kebab_plural}/",
        ]

        seen = set()
        out = []
        for c in candidates:
            if c not in seen:
                seen.add(c)
                out.append(c)
        return out

    for f in model_cls._meta.get_fields():
        if not isinstance(f, dj_models.ForeignKey):
            continue

        fk_name = f.name

        # Skip any explicitly ignored audit (or other) fields
        if fk_name in ignore_fk_names:
            continue

        rel_model = f.remote_field.model

        # label field override or auto-choose
        label_field = label_overrides.get(fk_name) or choose_label_field(rel_model)

        # endpoint override handling (string or list)
        if fk_name in fk_overrides:
            override = fk_overrides[fk_name]
            if isinstance(override, (list, tuple)):
                endpoints = list(override)
            else:
                endpoints = [str(override)]
            preferred = endpoints[0] if endpoints else None
        else:
            endpoints = build_candidates_for_rel(rel_model)
            preferred = endpoints[0] if endpoints else None

        # Provide both a preferred 'endpoint' and an 'endpoints' list for robustness
        # Preserve any existing field_meta configuration (like 'default', 'fk_endpoint', etc.)
        existing_meta = field_meta.get(fk_name, {})
        field_meta[fk_name] = {
            "type": existing_meta.get("type", "select"),
            "endpoint": existing_meta.get("fk_endpoint") or existing_meta.get("endpoint") or preferred,
            "endpoints": endpoints,
            "label_field": label_field,
            **{k: v for k, v in existing_meta.items() if k not in ["type", "endpoint", "endpoints", "label_field"]}
        }

        # Annotate nested_field_defs entries that reference this fk_name
        for nd_key, nd_list in nested_defs.items():
            if not isinstance(nd_list, list):
                continue
            new_list = []
            changed = False
            for entry in nd_list:
                entry_copy = dict(entry)
                if entry_copy.get("name") == fk_name:
                    # Use setdefault so explicit nested defs in config are preserved
                    entry_copy.setdefault("fk_endpoint", preferred)
                    entry_copy.setdefault("endpoints", endpoints)
                    entry_copy.setdefault("label_field", label_field)
                    changed = True
                new_list.append(entry_copy)
            if changed:
                nested_defs[nd_key] = new_list

    cfg["field_meta"] = field_meta
    if nested_defs:
        cfg["nested_field_defs"] = nested_defs

    # Also update filter_config for FK fields to include endpoint information
    filter_config = dict(cfg.get("filter", {}))
    for fk_name, fk_meta in field_meta.items():
        # If this FK field is in filter_config and has type 'fk', add endpoint info
        if fk_name in filter_config and filter_config[fk_name].get("type") == "fk":
            filter_config[fk_name]["fk_endpoint"] = fk_meta.get("endpoint")
            filter_config[fk_name]["endpoint"] = fk_meta.get("endpoint")
            filter_config[fk_name]["label_field"] = fk_meta.get("label_field")

    if filter_config:
        cfg["filter"] = filter_config

    return cfg


# ------------------------------
# ViewSet registrations
# ------------------------------
class CompanyViewSetClass(MasterViewSet):
    """Company master data — narrower read scope than the other masters
    because company records carry banking/PAN/GST fields (see
    CompanyPermission)."""
    permission_classes = [CompanyPermission]


CompanyViewSet = CompanyViewSetClass.create_viewset(
    CompanyModel,
    CompanySerializer,
    config=enhance_config_with_fk(
        CompanyModel,
        {
            "search": ["iec", "name", "gst_number", "pan"],
            "filter": {
                "created_on": {"type": "date_range"},
            },
            "list_display": ["modified_on", "iec", "name", "pan", "gst_number", "address_line_1", "address_line_2"],
            "form_fields": [
                "name",
                "iec",
                "pan",
                "gst_number",
                "address",
                "address_line_1",
                "address_line_2",
                "logo",
                "signature",
                "stamp",
                "bill_colour",
                "bank_account_number",
                "bank_name",
                "ifsc_code",
                "account_type"
            ],
            "field_meta": {
                "account_type": {
                    "type": "select",
                    "choices": [
                        ("SAVINGS", "Savings"),
                        ("CURRENT", "Current"),
                        ("OD", "Overdraft"),
                    ]
                }
            }
        },
    ),
)

PortViewSet = MasterViewSet.create_viewset(
    PortModel,
    PortSerializer,
    config=enhance_config_with_fk(
        PortModel,
        {
            "search": ["code", "name"],
            "filter": [],
            "list_display": ["code", "name"],
            "form_fields": ["code", "name"],
        },
    ),
)

HSCodeViewSet = MasterViewSet.create_viewset(
    HSCodeModel,
    HSCodeSerializer,
    config=enhance_config_with_fk(
        HSCodeModel,
        {
            "search": ["hs_code", "product_description"],
            "filter": {
                "unit_price": {"type": "range"},
            },
            "list_display": ["hs_code", "product_description", "unit_price", "unit"],
            "form_fields": ["hs_code", "product_description", "unit_price", "basic_duty", "unit", "policy"],
        },
    ),
)

HeadSIONNormsViewSet = MasterViewSet.create_viewset(
    HeadSIONNormsModel,
    HeadSIONNormsSerializer,
    config=enhance_config_with_fk(
        HeadSIONNormsModel,
        {
            "search": ["name"],
            "list_display": ["id", "name"],
            "form_fields": ["name"],
        },
    ),
)

# Example nested defs — we explicitly mark hs_code as a select and point it at /api/head-norms/
example_nested_field_defs = {
    "export_norm": [
        {"name": "id", "type": "integer", "label": "ID", "required": True},
        {"name": "description", "type": "string", "label": "Description", "required": True},
        {"name": "quantity", "type": "number", "label": "Quantity", "required": True},
        {"name": "unit", "type": "string", "label": "Unit", "required": True},
    ],
    "import_norm": [
        {"name": "id", "type": "integer", "label": "ID", "required": True},
        {"name": "serial_number", "type": "number", "label": "Serial Number", "required": True},
        {"name": "description", "type": "string", "label": "Description", "required": True},
        {"name": "quantity", "type": "number", "label": "Quantity", "required": True},
        {"name": "unit", "type": "string", "label": "Unit", "required": True},
        # <-- explicit override: treat hsn_code as FK select pointing to hs-codes router
        {
            "name": "hsn_code",
            "type": "string",
            "label": "HSN Code",
            "required": False,
            "fk_endpoint": f"{API_PREFIX}hs-codes/",  # preferred single endpoint
            "endpoints": [f"{API_PREFIX}hs-codes/"],  # alternatives (here only one)
            "label_field": "hs_code",  # Use hs_code field as label, not id
        },
    ],
    "notes": [
        {"name": "id", "type": "integer", "label": "ID", "required": False},
        {"name": "note_text", "type": "textarea", "label": "Note", "required": True},
        {"name": "display_order", "type": "number", "label": "Display Order", "required": False, "default": 0},
    ],
    "conditions": [
        {"name": "id", "type": "integer", "label": "ID", "required": False},
        {"name": "condition_text", "type": "textarea", "label": "Condition", "required": True},
        {"name": "display_order", "type": "number", "label": "Display Order", "required": False, "default": 0},
    ],
}

SionNormClassViewSet = MasterViewSet.create_viewset(
    SionNormClassModel,
    SionNormClassNestedSerializer,
    config=enhance_config_with_fk(
        SionNormClassModel,
        {
            "search": ["norm_class", "description", "import_norm__description", "export_norm__description"],
            "filter": {
                "head_norm": {"type": "fk", "fk_endpoint": "/masters/head-norms/", "label_field": "name"},
                # "boolean" is not a recognized filter type in
                # apply_advanced_filters (only "exact" handles the
                # string->bool coercion) — using it here silently made
                # ?is_active=true/false a no-op, so every one of the
                # ~2,000 SION norm classes (all but a handful inactive)
                # was returned regardless of the filter. "exact" is the
                # same type PurchaseStatus's own is_active filter uses.
                "is_active": {"type": "exact", "default": True},
            },
            "list_display": ["norm_class", "description", "head_norm_name", "is_active"],
            "form_fields": ["norm_class", "description", "head_norm", "is_active"],
            "fk_endpoint_overrides": {
                "head_norm": "/masters/head-norms/"
            },
            "nested_field_defs": example_nested_field_defs,
            "default_filters": {"is_active": True},
        },
    ),
)

SIONExportViewSet = MasterViewSet.create_viewset(
    SIONExportModel,
    SIONExportSerializer,
    config=enhance_config_with_fk(
        SIONExportModel,
        {
            "search": [],
            "filter": [],
            "list_display": ["id"],
            "form_fields": [],
        },
    ),
)

SIONImportViewSet = MasterViewSet.create_viewset(
    SIONImportModel,
    SIONImportSerializer,
    config=enhance_config_with_fk(
        SIONImportModel,
        {
            "search": [],
            "filter": [],
            "list_display": ["id"],
            "form_fields": [],
        },
    ),
)

ProductDescriptionViewSet = MasterViewSet.create_viewset(
    ProductDescriptionModel,
    ProductDescriptionSerializer,
    config=enhance_config_with_fk(
        ProductDescriptionModel,
        {
            "form_fields": ["product_description"],
            "search": ["product_description"],
            "filter": {
                "hs_code": {"type": "exact"},
                "product_description": {"type": "icontains"},
            }
        }
    ),
)

UnitPriceViewSet = MasterViewSet.create_viewset(
    UnitPriceModel,
    UnitPriceSerializer,
    config=enhance_config_with_fk(UnitPriceModel, {"form_fields": ["name", "label", "unit_price"]}),
)

GroupViewSet = MasterViewSet.create_viewset(
    ItemGroupModel,
    GroupSerializer,
    config=enhance_config_with_fk(
        ItemGroupModel,
        {
            "search": ["name"],
            "filter": {},
            "list_display": ["name"],
            "form_fields": ["name"],
            "ordering": ["name"]
        }
    ),
)

ItemHeadViewSet = MasterViewSet.create_viewset(
    ItemHeadModel,
    ItemHeadSerializer,
    config=enhance_config_with_fk(
        ItemHeadModel,
        {
            "search": ["name"],
            "filter": {
                "is_restricted": {"type": "exact"},
            },
            "list_display": ["name", "unit_rate", "is_restricted", "restriction_norm", "restriction_percentage"],
            "form_fields": ["name", "unit_rate", "is_restricted", "restriction_norm", "restriction_percentage",
                            "dict_key"],
            "fk_endpoint_overrides": {
                "restriction_norm": "/masters/sion-classes/"
            },
            "label_field_overrides": {
                "restriction_norm": "norm_class"
            },
        }
    ),
)

class ItemNameMasterViewSet(MasterViewSet):
    def get_queryset(self):
        queryset = super().get_queryset().filter(is_tombstone=False)
        if self.action == "list" and self.request.query_params.get("top_level") == "true":
            queryset = queryset.filter(parent__isnull=True)
        return queryset

    @action(detail=True, methods=["get"], url_path="deletion-preview")
    def deletion_preview(self, request, **kwargs):
        from apps.license.services.item_name_retirement import preview_retirement

        item = self.get_object()
        if not item.parent_id:
            raise ValidationError({"detail": "Select a child Item Name."})
        return Response(preview_retirement(item))

    @transaction.atomic
    def perform_destroy(self, instance):
        if instance.norm_memberships.exists() or instance.child_memberships.exists():
            raise ValidationError({"detail": "This Item Name belongs to norm memberships. Review those memberships first."})
        if instance.sub_items.exists():
            raise ValidationError({"detail": "This Item Name has sub-items."})
        if not instance.parent_id:
            raise ValidationError({"detail": "Use the Item Name merge workflow to delete a canonical Item Name."})

        from apps.license.services.item_name_retirement import retire_child

        choice = self.request.data.get("choice")
        if choice not in ("map_to_parent", "unmap"):
            raise ValidationError({"detail": "Review the child deletion preview and confirm a mapping option."})
        locked = {
            row.pk: row for row in ItemNameModel.objects.select_for_update()
            .filter(pk__in=[instance.pk, instance.parent_id]).order_by("pk")
        }
        item = locked[instance.pk]
        if item.is_tombstone or item.parent_id != instance.parent_id:
            raise ValidationError({"detail": "This Item Name changed. Review the deletion preview again."})
        retire_child(item, choice=choice, preview_token=self.request.data.get("preview_token"), user=self.request.user)
        serializer = self.get_serializer(item, data={"is_active": False, "is_tombstone": True}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.validated_data["is_tombstone"] = True
        self.perform_update(serializer)

    @action(detail=True, methods=["post"], url_path="merge")
    def merge(self, request, **kwargs):
        from apps.core.services.item_name_merge import MergeValidationError, execute_api_merge

        source = self.get_object()
        try:
            result = execute_api_merge(
                source.pk,
                target_item_name_id=request.data.get("target_item_name_id"),
                confirm=request.data.get("confirm") is True,
                user=request.user,
            )
        except MergeValidationError as exc:
            if isinstance(exc.detail, dict) and exc.detail.get("error") == "MERGE_CONFLICT":
                return Response(exc.detail, status=400)
            raise ValidationError(exc.detail) from exc
        return Response(result)


ItemNameViewSet = ItemNameMasterViewSet.create_viewset(
    ItemNameModel,
    ItemNameSerializer,
    config=enhance_config_with_fk(
        ItemNameModel,
        {
            "search": ["name", "parent__name", "group__name", "norms__norm_class"],
            "filter": {
                "group": {"type": "fk", "fk_endpoint": "/masters/groups/", "label_field": "name"},
                "is_active": {"type": "exact"},
                "norms": {
                    "type": "m2m",
                    "fk_endpoint": "/masters/sion-classes/?is_active=true",
                    "label_field": "norm_class",
                    "display_field": "label",
                    "async": True
                },
                "norm_class": {"type": "related_exact", "lookup": "norms__norm_class"},
            },
            "list_display": [
                "group__name", "name", "parent_name", "sub_item_names", "norm_details",
                "display_order", "restriction_percentage",
            ],
            "form_fields": ["name", "parent", "is_active", "norms", "display_order", "restriction_percentage"],
            "fk_endpoint_overrides": {
                "group": "/masters/groups/",
                "norms": "/masters/sion-classes/?is_active=true"
            },
            "field_meta": {
                "parent": {
                    "type": "fk",
                    "fk_endpoint": "/masters/item-names/?top_level=true&is_active=true",
                    "label_field": "name",
                    "label": "Parent Item Name",
                    "help_text": "Select a parent to create a sub-item. Leave blank for a top-level Item Name.",
                },
                "norms": {
                    "type": "fk_multi",
                    "fk_endpoint": "/masters/sion-classes/?is_active=true",
                    "label_field": "norm_class",
                    "label": "Norms",
                },
            },
            "label_field_overrides": {
                "norms": "norm_class"
            },
            "ordering": ["group__name", "name"]
        }
    ),
)

# Read-path N+1 fixes (query count independent of page size). The factory builds
# ``queryset = model.objects.order_by("pk")``; swap in an equivalent queryset
# that also prefetches what the serializers read per row.
SionNormClassViewSet.queryset = (
    SionNormClassModel.objects
    .select_related("head_norm")
    .prefetch_related(
        "export_norm",
        Prefetch("import_norm", queryset=SIONImportModel.objects.select_related("hsn_code")),
        "notes",
        "conditions",
    )
    .order_by("pk")
)
ItemNameViewSet.queryset = (
    ItemNameModel.objects
    .select_related("group", "sion_norm_class", "parent")
    .prefetch_related(
        "norms",
        Prefetch(
            "sub_items",
            queryset=ItemNameModel.objects.filter(is_active=True, is_tombstone=False),
            to_attr="_active_sub_items",
        ),
        # DB-ordered (collation-identical) list for ``norm_details``.
        Prefetch(
            "norms",
            queryset=SionNormClassModel.objects.order_by("norm_class"),
            to_attr="_norms_by_class",
        ),
    )
    .order_by("pk")
)

TransferLetterViewSet = MasterViewSet.create_viewset(
    TransferLetterModel,
    TransferLetterSerializer,
    config={
        "search": ["name"],
        "filter": {},
        "list_display": ["name"],
        "form_fields": ["name", "tl"],
        "ordering": ["name"]
    },
)

ExchangeRateViewSet = MasterViewSet.create_viewset(
    ExchangeRateModel,
    ExchangeRateSerializer,
    config={
        "search": ["date"],
        "filter": {},
        "list_display": ["date", "usd", "euro", "pound_sterling", "chinese_yuan", "is_active"],
        "nested_field_defs": [
            {"field": "is_active", "label": "Active", "type": "boolean"}
        ],
        "form_fields": ["date", "usd", "euro", "pound_sterling", "chinese_yuan"],
        "ordering": ["-date"],  # Latest first
        "field_meta": {
            "date": {
                "label": "Date",
                "type": "date",
                "required": True,
                "help_text": "Date of the exchange rate (latest date will be the active rate)"
            },
            "usd": {
                "label": "USD to INR",
                "type": "number",
                "required": True,
                "step": "0.0001",
                "help_text": "US Dollar to INR exchange rate"
            },
            "euro": {
                "label": "Euro to INR",
                "type": "number",
                "required": True,
                "step": "0.0001",
                "help_text": "Euro to INR exchange rate"
            },
            "pound_sterling": {
                "label": "GBP to INR",
                "type": "number",
                "required": True,
                "step": "0.0001",
                "help_text": "Pound Sterling to INR exchange rate"
            },
            "chinese_yuan": {
                "label": "CNY to INR",
                "type": "number",
                "required": True,
                "step": "0.0001",
                "help_text": "Chinese Yuan to INR exchange rate"
            }
        }
    },
)

# Add this at the end of core/views/views.py:

PurchaseStatusViewSet = MasterViewSet.create_viewset(
    PurchaseStatus,
    PurchaseStatusSerializer,
    config={
        "search": ["code", "label"],
        "filter": {
            "is_active": {"type": "exact"},
            "code": {"type": "exact"},
        },
        "list_display": ["code", "label", "is_active", "display_order"],
        "form_fields": ["code", "label", "is_active", "display_order"],
        "ordering": ["display_order", "label"],
        "field_meta": {
            "code": {
                "label": "Code",
                "type": "text",
                "required": True,
                "max_length": 2,
                "help_text": "2-letter code for the purchase status"
            },
            "label": {
                "label": "Label",
                "type": "text",
                "required": True,
                "help_text": "Display label for the purchase status"
            },
            "is_active": {
                "label": "Active",
                "type": "boolean",
                "default": True,
                "help_text": "Whether this status should be shown in dropdowns"
            },
            "display_order": {
                "label": "Display Order",
                "type": "number",
                "default": 0,
                "help_text": "Order for displaying in dropdowns (lower numbers first)"
            }
        }
    },
)


SchemeCodeViewSet = MasterViewSet.create_viewset(
    SchemeCode,
    SchemeCodeSerializer,
    config={
        "search": ["code", "label"],
        "filter": {
            "code": {"type": "exact"},
        },
        "list_display": ["code", "label"],
        "form_fields": ["code", "label"],
        "ordering": ["code"],
        "field_meta": {
            "code": {"label": "Code", "type": "text", "required": True, "max_length": 10},
            "label": {"label": "Label", "type": "text", "required": True, "max_length": 100},
        },
    },
)
# Look up by the `code` field rather than PK so URLs like
# /api/masters/scheme-codes/26/ resolve (matches the pre-FK contract where the
# license response carries the code string, not the PK).
SchemeCodeViewSet.lookup_field = "code"
SchemeCodeViewSet.lookup_value_regex = "[^/]+"


NotificationNumberViewSet = MasterViewSet.create_viewset(
    NotificationNumber,
    NotificationNumberSerializer,
    config={
        "search": ["code", "label"],
        "filter": {
            "code": {"type": "exact"},
        },
        "list_display": ["code", "label"],
        "form_fields": ["code", "label"],
        "ordering": ["code"],
        "field_meta": {
            "code": {"label": "Code", "type": "text", "required": True, "max_length": 10},
            "label": {"label": "Label", "type": "text", "required": True, "max_length": 100},
        },
    },
)
NotificationNumberViewSet.lookup_field = "code"
# Real codes contain slashes (e.g. "025/2023"). Clients send them URL-encoded
# (`025%2F2023`), but Django decodes `%2F` before routing, so the lookup must
# accept "/"-separated non-empty segments. `[^/]+` made every such record 404
# on detail/edit/delete. The list-level `export/` route is registered first.
# NOTE: a future `@action(detail=True)` here would be shadowed by this pattern
# (`025/2023/<action>/` reads as code `025/2023/<action>`) — use a list action.
NotificationNumberViewSet.lookup_value_regex = "[^/]+(?:/[^/]+)*"

# Generic bulk actions stay OFF for masters that feed licence CIF/balance and
# SION planning (norms cascade to export/import items; exchange rates price
# CIF). Single edit/delete is unchanged. Enabling bulk here is an owner decision.
for _viewset in (HeadSIONNormsViewSet, SionNormClassViewSet, SIONExportViewSet, SIONImportViewSet, ExchangeRateViewSet):
    _viewset.bulk_enabled = False
del _viewset
