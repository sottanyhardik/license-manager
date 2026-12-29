"""
Item-wise Pivot Report

Shows licenses with items as column headers, displaying quantities and values per item.
Similar to the GE DFIA report format.

Facade module: the implementation is split across ``item_pivot_helpers``,
``item_pivot_generate``, ``item_pivot_row`` and ``item_pivot_excel``; every
name is re-exported here so existing imports / patches keep working.
"""

import hashlib
import logging
from collections import defaultdict  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
from apps.core.utils.exceptions import api_error
from decimal import Decimal  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
from typing import Dict, List, Any  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches

from django.db.models import Prefetch  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
from django.core.cache import cache
from django.http import JsonResponse, HttpResponse  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
from rest_framework import viewsets
from rest_framework.decorators import action
from apps.accounts.permissions import ReportPermission
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.constants import DEC_0, DEC_000, GE, MI, CO  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
from apps.core.models import ItemNameModel  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
from apps.license.models import (
    LicenseDetailsModel, LicenseImportItemsModel,  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
    LicenseExportItemModel, LicenseTransferModel,  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
)
from apps.license.services.a3627_classifier import registry_version
from apps.license.services.planning_group_labels import membership_version
from apps.license.services.plan_grouping import (
    merge_planned_import_items as _merge_planned_import_items,  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
    merge_items_for_classification as _merge_items_for_classification,  # noqa: F401  re-export: facade module, names consumed via old view-module path/patches
)
from apps.license.api.views.item_report import _ExcelPassthroughRenderer
from apps.license.api.views.item_pivot_helpers import (  # noqa: F401  (re-exports)
    PIVOT_ITEM_FIELDS,
    PIVOT_ALWAYS_SHOWN_FIELDS,
    PIVOT_ITEM_TINTS,
    _pivot_item_fill,
    _pivot_has_value,
    _pivot_item_fields,
    _fit_sheet_columns,
    TOTAL_SUMMARY_TITLE,
    ITEM_SUMMARY_EXCEL_METRICS,
    _item_summary_name,
    _item_summary_rows_from_matrix,
    _item_summary_rows_from_projection,
    _item_summary_subtotal,
    _write_item_summary_table,
    _safe_int,
    _effective_planned_cif,
    _effective_planned_quantity,
    _build_notification_summary,
    _xlsx_safe_row,
    _planning_split_sheet_rows,
    _write_notification_summary_block,
)
from apps.license.api.views.item_pivot_excel import ItemPivotExcelMixin
from apps.license.api.views.item_pivot_generate import ItemPivotGenerateMixin
from apps.license.api.views.item_pivot_intelligence import (  # noqa: E501
    ItemPivotConsolidationMixin, ItemPivotIntelligenceMixin, ItemPivotItemNameMappingMixin, ItemPivotMappingChangeMixin, ItemPivotMatchingMixin,
    ItemPivotMultiProductMixin, ProductIntelligenceMixin,
)
from apps.license.api.views.item_pivot_row import ItemPivotRowMixin

logger = logging.getLogger(__name__)


class ItemPivotReportView(ItemPivotGenerateMixin, ItemPivotRowMixin, ItemPivotExcelMixin, APIView):
    """
    Report showing licenses with items as columns (pivot format).

    GET parameters:
        - format: 'json' or 'excel' (default: json)
        - days: Number of days to look back (default: 30)
    """
    permission_classes = [ReportPermission]
    # Without this, DRF's own content negotiation intercepts ?format=excel
    # before get() ever runs and raises Http404 (rest_framework.negotiation.
    # DefaultContentNegotiation.filter_renderers has no renderer whose
    # `.format` is 'excel', since DEFAULT_RENDERER_CLASSES only registers
    # JSONRenderer) — i.e. the Export button 404s outright. Registering the
    # passthrough renderer (same fix already applied to ItemReportView) makes
    # 'excel' a recognised format so content negotiation succeeds; the view
    # still returns a plain StreamingHttpResponse for excel, so this renderer
    # is never actually invoked.
    renderer_classes = [JSONRenderer, _ExcelPassthroughRenderer]

    def get(self, request, *args, **kwargs):
        output_format = request.GET.get('format', 'json').lower()
        days = _safe_int(request.GET.get('days'), 30)
        sion_norm = request.GET.get('sion_norm')
        company_ids = request.GET.get('company_ids')  # Comma-separated company IDs
        exclude_company_ids = request.GET.get('exclude_company_ids')  # Comma-separated company IDs to exclude
        min_balance = _safe_int(request.GET.get('min_balance'), 200)
        license_status = request.GET.get('license_status', 'active')
        expiry_date_from = request.GET.get('expiry_date_from')  # YYYY-MM-DD
        expiry_date_to = request.GET.get('expiry_date_to')      # YYYY-MM-DD
        purchase_status = request.GET.get('purchase_status')    # Comma-separated codes
        # Comma-separated licence numbers (exact match); trimmed, de-duplicated, empty tokens ignored.
        from apps.license.services.item_pivot_selection import MAX_LICENSE_NUMBERS, parse_license_numbers
        license_numbers = parse_license_numbers(request.GET.get('license_numbers')) or None
        if license_numbers and len(license_numbers) > MAX_LICENSE_NUMBERS:
            return JsonResponse({'error': f'Too many license numbers: {len(license_numbers)} (maximum {MAX_LICENSE_NUMBERS}).'}, status=400)

        # For Excel export, use streaming approach to avoid timeout
        if output_format == 'excel':
            try:
                return self.export_to_excel_streaming(days, sion_norm, company_ids, exclude_company_ids, min_balance, license_status, expiry_date_from, expiry_date_to, purchase_status, license_numbers=license_numbers)
            except Exception as e:
                logger.exception("Error exporting item pivot report to Excel")
                return JsonResponse(api_error('An internal error occurred.', e, __name__), status=500)

        # The pivot is a large, read-only DTO and may take several seconds to
        # calculate.  Cache by the complete normalized request so repeated tab
        # selections return the exact same payload without repeating the ORM
        # and balance-calculation work.  Existing `view:item_pivot*` signal
        # invalidation removes these entries whenever source data changes.
        cache_parts = tuple(sorted((key, tuple(request.GET.getlist(key))) for key in request.GET))
        # The classification registry version is part of the key: a changed rule or label
        # misses the cache at once instead of serving a pivot built by the old rules.
        cache_key = f"view:item_pivot:canonical-summary-v6:{registry_version()}:{membership_version()}:{hashlib.sha256(repr(cache_parts).encode()).hexdigest()}"
        cached_report = cache.get(cache_key)
        if cached_report is not None:
            return JsonResponse(cached_report, safe=False)

        # For JSON, generate full report
        try:
            report_data = self.generate_report(days, sion_norm, company_ids, exclude_company_ids, min_balance,
                                               license_status, expiry_date_from, expiry_date_to, purchase_status,
                                               license_numbers=license_numbers)
        except Exception as e:
            return JsonResponse(api_error('An internal error occurred.', e, __name__), status=500)

        cache.set(cache_key, report_data, timeout=300)
        return JsonResponse(report_data, safe=False)


class ItemPivotViewSet(ItemPivotItemNameMappingMixin, ItemPivotMappingChangeMixin, ItemPivotConsolidationMixin, ItemPivotMultiProductMixin, ProductIntelligenceMixin, ItemPivotMatchingMixin,
                       ItemPivotIntelligenceMixin, viewsets.ViewSet):
    """
    ViewSet for Item Pivot Report.

    Permissions: ReportPermission.
    """
    permission_classes = [ReportPermission]

    def list(self, request):
        """
        Get item pivot report.

        Query Parameters:
            days: Number of days to look back (default: 30)
        """
        view = ItemPivotReportView()
        return view.get(request)

    @action(detail=False, methods=['get'], url_path='snapshot')
    def snapshot(self, request):
        """Stored Item Pivot written when planning finished (``?sion_norm=`` blank = all norms)."""
        from apps.license.models import ItemPivotSnapshot
        row = ItemPivotSnapshot.objects.filter(sion_norm=request.GET.get('sion_norm', '')).first()
        if row is None:
            return Response({'detail': 'No snapshot yet; it is created when planning finishes.'}, status=404)
        return Response({
            'generated_at': row.generated_at, 'source': row.source, 'source_ref': row.source_ref,
            'license_count': row.license_count, 'report': row.payload,
        })

    @action(detail=False, methods=['get'], url_path='available-norms')
    def available_norms(self, request):
        """
        Get list of all active norm classes with their descriptions.
        Returns only norms that are marked as active (is_active=True) in SionNormClassModel.
        """
        try:
            # Get only active SION norm classes from the database
            from apps.core.models import SionNormClassModel
            active_norms_data = SionNormClassModel.objects.filter(
                is_active=True
            ).values('norm_class', 'description').order_by('norm_class')

            # Build result with norm_class and description
            result = [
                {
                    'norm_class': norm['norm_class'],
                    'description': norm['description'] or ''
                }
                for norm in active_norms_data
            ]

            return Response(result)
        except Exception as e:
            logger.exception("Error generating item pivot report")
            return Response(api_error('An internal error occurred.', e, __name__), status=500)

    @action(detail=False, methods=['get'], url_path='task-status/(?P<task_id>[^/.]+)')
    def task_status(self, request, task_id=None):
        """
        Check the status of an async Excel generation task.

        Returns:
            state: Task state (PENDING, PROGRESS, SUCCESS, FAILURE)
            current: Current progress (0-100)
            total: Total progress (100)
            status: Status message
            result: Result data (if completed)
        """
        from celery.result import AsyncResult

        task = AsyncResult(task_id)

        if task.state == 'PENDING':
            response = {
                'state': task.state,
                'current': 0,
                'total': 100,
                'status': 'Pending...'
            }
        elif task.state == 'PROGRESS':
            response = {
                'state': task.state,
                'current': task.info.get('current', 0),
                'total': task.info.get('total', 100),
                'status': task.info.get('status', '')
            }
        elif task.state == 'SUCCESS':
            response = {
                'state': task.state,
                'current': 100,
                'total': 100,
                'status': 'Completed!',
                'result': task.info
            }
        else:
            # Something went wrong
            response = {
                'state': task.state,
                'current': 100,
                'total': 100,
                'status': str(task.info) if task.info else 'Unknown error'
            }

        return Response(response)

    @action(detail=False, methods=['post'], url_path='update-balance')
    def update_balance(self, request):
        """
        Trigger high-priority task to update balance_cif, is_active, is_expired, and restrictions.

        This task:
        1. Updates balance_cif for all licenses using LicenseBalanceCalculator
        2. Updates is_expired based on license_expiry_date
        3. Updates is_null based on balance < $100
        4. Updates is_active based on expiry (mark inactive if expired)
        5. Checks and updates restriction flags on import items

        Returns:
            task_id: ID to check status using task-status endpoint
        """
        from apps.license.tasks import update_all_license_balances

        # Get license_status parameter from request body
        license_status = request.data.get('license_status', 'all')

        # Start the Celery task with high priority
        task = update_all_license_balances.apply_async(
            args=[license_status],
            priority=9  # High priority (0-9, 9 is highest)
        )

        return Response({
            'task_id': task.id,
            'status': 'PENDING',
            'license_status': license_status,
            'message': f'Balance update started for {license_status} licenses. Use the task_id to check status.'
        }, status=202)