# bill_of_entry/views/boe.py
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.decorators import action
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import BillOfEntryPermission, TransferLetterPermission, AccountAccessPermission
from apps.bill_of_entry.models import BillOfEntryModel, annotate_and_exclude_hidden
from apps.bill_of_entry.api.serializers import BillOfEntrySerializer
from apps.bill_of_entry.services import boe_service
from apps.bill_of_entry.services.boe_invoice_status import (
    INVOICE_STATUS_CHOICES,
    boe_ids_for_statuses,
    invoice_status_for_boes,
)
from apps.bill_of_entry.api.views_export import add_grouped_export_action
from apps.core.constants import TYPE_CHOICES, ROW_TYPE_CHOICES
from apps.core.filters import CombinedFilterBackend, EnhancedSearchFilter, AdvancedOrderingFilter
from apps.core.filtersets import BOEFilterSet
from apps.core.utils.exceptions import api_error
from apps.core.utils.transfer_letter import generate_transfer_letter_generic
from apps.core.views.master_view import MasterViewSet

# Nested field definitions for Bill of Entry
BOE_NESTED_FIELD_DEFS = {
    "item_details": [
        {"name": "id", "type": "text", "label": "ID", "read_only": True, "show_in_list": False},
        {
            "name": "sr_number", "type": "fk", "label": "License Item",
            "fk_endpoint": "/license-items/",
            "label_field": "description",
            "display_field": "item_description"
        },
        {"name": "cif_inr", "type": "number", "label": "CIF (INR)"},
        {"name": "cif_fc", "type": "number", "label": "CIF (FC)"},
        {"name": "qty", "type": "number", "label": "Quantity"},
    ],
}

# BOE ViewSet configuration
BOE_VIEWSET_CONFIG = {
    "search": [
        "bill_of_entry_number",
        "invoice_no",
        "product_name",
        "planning_target_item",
        "item_details__sr_number__license__license_number",
    ],
    "inline_editable": ["invoice_no"],
    "filter": {
        "company": {"type": "fk", "fk_endpoint": "/masters/companies/", "label_field": "name"},
        "exclude_company": {"type": "exclude_fk", "fk_endpoint": "/masters/companies/", "label_field": "name", "filter_field": "company"},
        "port": {"type": "fk", "fk_endpoint": "/masters/ports/", "label_field": "name"},
        "exclude_port": {"type": "exclude_fk", "fk_endpoint": "/masters/ports/", "label_field": "name", "filter_field": "port"},
        "bill_of_entry_date": {"type": "date_range"},
        "is_fetch": {"type": "exact"},
    },
    "list_display": [
        "bill_of_entry_number",
        "bill_of_entry_date",
        "port__name",
        "company__name",
        "product_name",
        "total_fc",
        "total_inr",
        "total_quantity",
        "invoice_no",
        "licenses",
    ],
    "form_fields": [
        "bill_of_entry_number",
        "bill_of_entry_date",
        "port",
        "allotment",
        "company",
        "exchange_rate",
        "product_name",
        "planning_target_item",
        "invoice_no",
        "invoice_date",
        "appraisement",
        "ooc_date",
        "cha",
        "comments",
    ],
    "ordering": ["bill_of_entry_date", "bill_of_entry_number"],
    "nested_field_defs": BOE_NESTED_FIELD_DEFS,
    "nested_list_display": {
        "item_details": [
            "license_number",
            "item_description",
            "hs_code",
            "qty",
            "cif_fc",
            "cif_inr",
        ],
    },
    "field_meta": {
        "company": {"type": "fk", "fk_endpoint": "/masters/companies/", "label_field": "name"},
        "port": {"type": "fk", "fk_endpoint": "/masters/ports/", "label_field": "name"},
        "allotment": {"type": "m2m", "fk_endpoint": "/allotments/?is_boe=false", "label_field": "display_label"},
        "planning_target_item": {"type": "fk", "fk_endpoint": "/masters/item-names/?is_active=true", "label_field": "name"},
        "row_type": {"type": "select", "choices": list(ROW_TYPE_CHOICES)},
        "transaction_type": {"type": "select", "choices": list(TYPE_CHOICES)},
    }
}

BaseBillOfEntryViewSet = MasterViewSet.create_viewset(
    BillOfEntryModel,
    BillOfEntrySerializer,
    config=BOE_VIEWSET_CONFIG
)


_MAX_PK = 2147483647


class BillOfEntryViewSet(BaseBillOfEntryViewSet):
    """BOE ViewSet with custom filtering, invoice tracking, and business operations."""

    permission_classes = [BillOfEntryPermission]
    def perform_destroy(self, instance):
        try:
            super().perform_destroy(instance)
        except DjangoValidationError as exc:
            raise ValidationError({"detail": exc.messages}) from exc

    ordering = ["-bill_of_entry_date", "-bill_of_entry_number"]
    filterset_class = BOEFilterSet
    filter_backends = [CombinedFilterBackend, EnhancedSearchFilter, AdvancedOrderingFilter]
    search_fields = [
        'bill_of_entry_number',
        'invoice_no',
        'product_name',
        'port__name',
        'company__name',
        'item_details__sr_number__license__license_number',
    ]
    ordering_fields = ['bill_of_entry_date', 'bill_of_entry_number', 'company__name', 'port__name']

    def get_permissions(self):
        """Override permissions for special actions."""
        if self.action == 'generate_transfer_letter':
            return [TransferLetterPermission()]
        if self.action == 'update_invoice_no':
            return [AccountAccessPermission()]
        return super().get_permissions()

    def get_queryset(self):
        """Apply custom filtering and performance optimizations."""
        queryset = super().get_queryset()

        # Apply select_related for FK optimization
        queryset = queryset.select_related('company', 'port')

        # Only heavy prefetch for detail views, not list
        if self.action in ['retrieve', 'update', 'partial_update']:
            # Prefetch related data to avoid N+1 queries for detail view
            queryset = queryset.prefetch_related(
                'item_details',
                'item_details__sr_number',
                'item_details__sr_number__hs_code',
                'item_details__sr_number__license',
                'item_details__sr_number__license__purchase_status',
                'item_details__sr_number__license__exporter',
                'item_details__sr_number__license__ownership__current_owner',
                'item_details__sr_number__items',
                'allotment',
            )
            return queryset

        # Light prefetch for list view only
        # The serializer reads each row's sr_number -> license (+purchase_status,
        # hs_code) and each allotment's company; prefetch them so those reads
        # are constant per page rather than per row.
        queryset = queryset.prefetch_related(
            'item_details',
            'item_details__sr_number',
            'item_details__sr_number__hs_code',
            'item_details__sr_number__license',
            'item_details__sr_number__license__purchase_status',
            'item_details__sr_number__license__exporter',
            'item_details__sr_number__license__ownership__current_owner',
            'allotment',
            'allotment__company',
        )

        # Additive, read-only: every BOE linked to one allotment (allotment
        # workspace BOE tab). Bypasses the legacy is_invoice default so the
        # complete linkage is shown; BOE permissions still apply.
        allotment_param = self.request.query_params.get('allotment')
        if allotment_param:
            try:
                allotment_pk = int(allotment_param)
            except (TypeError, ValueError):
                return queryset.none()
            return queryset.filter(allotment=allotment_pk).distinct()

        # Handle available_for_trade filtering
        statuses = self._requested_invoice_statuses()
        if self.request.query_params.get('available_for_trade') == 'true':
            queryset = annotate_and_exclude_hidden(queryset)
            if statuses:
                queryset = queryset.filter(pk__in=boe_ids_for_statuses(statuses, queryset))
            return queryset

        # invoice_status (additive): when given, it replaces the legacy
        # is_invoice default so e.g. invoiced/hidden BOEs are reachable.
        if statuses:
            if self.request.query_params.get('is_invoice') is not None:
                queryset = self._apply_invoice_filter(queryset)
            return queryset.filter(pk__in=boe_ids_for_statuses(statuses, queryset))

        # Apply is_invoice filter with defaults
        return self._apply_invoice_filter(queryset)

    def _requested_invoice_statuses(self):
        raw = self.request.query_params.get('invoice_status') or ''
        valid = {value for value, _label in INVOICE_STATUS_CHOICES}
        requested = [p.strip().lower() for p in raw.split(',') if p.strip()]
        unknown = sorted(set(requested) - valid)
        if unknown:
            # Reject instead of silently falling back to the legacy default.
            raise ValidationError({
                'invoice_status': f"Unknown value(s): {', '.join(unknown)}. Allowed: {', '.join(sorted(valid))}."
            })
        return requested

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        if page is not None:
            # One bulk resolution per page keeps the list query count constant.
            self._invoice_status_map = invoice_status_for_boes(page)
        return page

    def get_serializer_context(self):
        context = super().get_serializer_context()
        status_map = getattr(self, '_invoice_status_map', None)
        if status_map is not None:
            context['invoice_status_map'] = status_map
        return context

    def _apply_invoice_filter(self, queryset):
        """Apply is_invoice filter logic."""
        is_invoice = self.request.query_params.get('is_invoice', 'false').lower()

        if is_invoice == 'all':
            return queryset
        elif is_invoice in ('true', '1', 'yes'):
            return queryset.filter(Q(invoice_no__isnull=False) & ~Q(invoice_no=''))
        else:
            return queryset.filter(Q(invoice_no__isnull=True) | Q(invoice_no=''))

    def apply_advanced_filters(self, qs, params, filter_config):
        """Exclude is_invoice from advanced filter processing (handled in get_queryset)."""
        params_copy = params.copy() if hasattr(params, 'copy') else dict(params)
        params_copy.pop('is_invoice', None)
        params_copy.pop('invoice_status', None)
        return super().apply_advanced_filters(qs, params_copy, filter_config)

    def retrieve(self, request, *args, **kwargs):
        """Include current BOE's allotments in metadata for edit mode."""
        response = super().retrieve(request, *args, **kwargs)
        # The serialized `allotment` field already holds the BOE's allotment
        # pks (from the prefetch), so no second get_object()/query is needed.
        current_allotment_ids = list(response.data.get('allotment') or [])

        if 'metadata' in response.data and current_allotment_ids:
            fields = response.data['metadata'].get('fields', {})
            if 'allotment' in fields:
                ids_str = ','.join(map(str, current_allotment_ids))
                fields['allotment']['fk_endpoint'] = f"/allotments/?is_boe=false_or_current&current_boe_allotments={ids_str}"

        return response

    def list(self, request, *args, **kwargs):
        """Inject is_invoice into filter_config for UI."""
        response = super().list(request, *args, **kwargs)
        if isinstance(response.data, dict) and 'filter_config' in response.data:
            response.data['filter_config']['is_invoice'] = {
                'type': 'exact',
                'label': 'Has Invoice No.'
            }
            response.data['filter_config']['invoice_status'] = {
                'type': 'exact',
                'label': 'Invoice Status',
                'choices': [list(c) for c in INVOICE_STATUS_CHOICES],
            }
        return response

    @action(detail=False, methods=['get'], url_path='fetch-allotment-details')
    def fetch_allotment_details(self, request):
        """Fetch allotment details by ID, excluding items already in current BOE."""
        allotment_id = request.query_params.get('allotment_id')
        boe_id = request.query_params.get('boe_id')

        if not allotment_id:
            return Response({'error': 'allotment_id is required'}, status=400)

        # Owner decision D8: invalid id -> 400, unknown allotment -> 404.
        try:
            allotment_pk = int(allotment_id)
        except (TypeError, ValueError):
            return Response({'error': 'allotment_id must be an integer'}, status=400)
        boe_pk = None
        if boe_id:
            try:
                boe_pk = int(boe_id)
            except (TypeError, ValueError):
                return Response({'error': 'boe_id must be an integer'}, status=400)
        # D8 range: ids must fit a 32-bit positive AutoField.
        if not 1 <= allotment_pk <= _MAX_PK:
            return Response({'error': 'allotment_id must be an integer'}, status=400)
        if boe_pk is not None and not 1 <= boe_pk <= _MAX_PK:
            return Response({'error': 'boe_id must be an integer'}, status=400)

        try:
            return Response(boe_service.fetch_allotment_item_details(
                allotment_id=allotment_pk,
                boe_id=boe_pk,
            ))
        except ObjectDoesNotExist:
            # Only the allotment lookup can raise here: the service swallows
            # a missing boe_id (new-BOE case).
            return Response({'error': 'Allotment not found'}, status=404)
        except Exception as e:
            return Response(api_error('Failed to fetch allotment details', e, __name__), status=500)

    @action(detail=True, methods=['post'], url_path='generate-transfer-letter')
    def generate_transfer_letter(self, request, pk=None):
        """Generate transfer letter for BOE."""
        boe = get_object_or_404(BillOfEntryModel.objects.select_related('company'), id=pk)
        return generate_transfer_letter_generic(boe, request, instance_type='boe')

    @action(detail=True, methods=['post'], url_path='update-product-name')
    def update_product_name(self, request, pk=None):
        """Update product_name from item_details if empty."""
        boe = get_object_or_404(BillOfEntryModel, id=pk)
        result = boe_service.update_product_name_for_boe(boe)

        status_code = 400 if (not result["success"] and result["message"].startswith("No items")) else 200
        return Response(result, status=status_code)

    @action(detail=True, methods=['post'], url_path='resolve-dispute')
    def resolve_dispute(self, request, pk=None):
        """Clear is_dispute flag on all RowDetails of a BOE."""
        boe = get_object_or_404(BillOfEntryModel, id=pk)
        return Response(boe_service.resolve_dispute(boe))

    @action(detail=True, methods=['post'], url_path='merge')
    def merge_boe(self, request, pk=None):
        """Merge a source BOE into this (target) BOE."""
        target_boe = get_object_or_404(BillOfEntryModel, id=pk)
        source_boe_id = request.data.get('source_boe_id')

        try:
            result = boe_service.merge_boe(target_boe, source_boe_id=source_boe_id, user=request.user)
        except ValueError as exc:
            msg = str(exc)
            status_code = 404 if "not found" in msg else 400
            return Response({'error': msg}, status=status_code)

        return Response(result)

    @action(detail=False, methods=['post'], url_path='bulk-update-product-names')
    def bulk_update_product_names(self, request):
        """Bulk update product_name for BOEs with empty product_name."""
        return Response(boe_service.bulk_update_product_names())

    @action(detail=False, methods=['post', 'get'], url_path='fetch-dgft-ownership')
    def fetch_dgft_ownership(self, request):
        """POST: start a background DGFT owner/transfer-status refresh for every licence with BOE rows.
        GET ?token=: progress of the job started by this user."""
        from apps.bill_of_entry.models import RowDetails
        from apps.bill_of_entry.tasks import refresh_progress, start_refresh

        if request.method == 'GET':
            return refresh_progress(request)
        ids = sorted(RowDetails.objects.filter(sr_number__license_id__isnull=False)
                     .values_list('sr_number__license_id', flat=True).distinct())
        return start_refresh(request, ids)

    @action(detail=True, methods=['post'], url_path='update-invoice-no')
    def update_invoice_no(self, request, pk=None):
        """Update invoice_no field (ACCOUNT_ACCESS or BOE_MANAGER only)."""
        boe = get_object_or_404(BillOfEntryModel, pk=pk)
        try:
            result = boe_service.update_invoice_no(boe, invoice_no=request.data.get('invoice_no', ''))
        except ValueError as exc:
            # Owner decision D1: the service rejects invoice_no changes on a
            # genuinely hidden BOE (use restore/hide instead).
            return Response({'error': str(exc)}, status=400)
        return Response(result)


# Add grouped export functionality
BillOfEntryViewSet = add_grouped_export_action(BillOfEntryViewSet)
