"""
Django-Filter FilterSets for License Manager

Pre-configured FilterSets for common filtering patterns.
"""

from datetime import date, timedelta

from django.db.models import Q
from django_filters import rest_framework as filters
from apps.core.business_rules.policy import EXPIRING_SOON_DAYS


def _csv_values(value):
    return [part.strip() for part in str(value).split(',') if part.strip()] if value else []


def _csv_ints(value):
    return [int(part) for part in _csv_values(value) if part.isdigit()]


def _filter_csv_ids(queryset, field_name, value):
    ids = _csv_ints(value)
    if ids:
        return queryset.filter(**{f'{field_name}__in': ids})
    return queryset


def _filter_recent_days(queryset, field_name, value):
    if value:
        cutoff_date = date.today() - timedelta(days=value)
        return queryset.filter(**{f'{field_name}__gte': cutoff_date})
    return queryset


def _filter_company_ids(queryset, field_name, value):
    """
    Filter queryset by comma-separated company IDs.

    Args:
        queryset: Django queryset to filter
        field_name: Field name to filter on (e.g., 'company_id' or 'license__company_id')
        value: Comma-separated company IDs as string

    Returns:
        Filtered queryset
    """
    return _filter_csv_ids(queryset, field_name, value)


# ============================================================================
# Base FilterSets
# ============================================================================

class BaseFilterSet(filters.FilterSet):
    """
    Base FilterSet with common filters.

    Includes:
    - created_at range
    - updated_at range
    - search across common fields
    """

    created_at_from = filters.DateFilter(field_name='created_at', lookup_expr='gte')
    created_at_to = filters.DateFilter(field_name='created_at', lookup_expr='lte')
    updated_at_from = filters.DateFilter(field_name='updated_at', lookup_expr='gte')
    updated_at_to = filters.DateFilter(field_name='updated_at', lookup_expr='lte')


class AuditFilterSet(BaseFilterSet):
    """
    FilterSet for models with audit fields (created_by, updated_by).
    """

    created_by = filters.NumberFilter(field_name='created_by_id')
    updated_by = filters.NumberFilter(field_name='updated_by_id')


# ============================================================================
# License FilterSets
# ============================================================================

class LicenseFilterSet(BaseFilterSet):
    """
    Comprehensive FilterSet for License model.

    Supports filtering by:
    - Company (single or multiple)
    - License dates (range)
    - Expiry dates (range)
    - Status (active, expired, expiring soon)
    - Balance (range)
    - Purchase status
    - License number (exact or contains)
    """

    # Exporter filters (Company)
    exporter_id = filters.NumberFilter(field_name='exporter_id')
    exporter_ids = filters.CharFilter(method='filter_exporter_ids', label='Exporter IDs (comma-separated)')

    # Legacy company filters (mapped to exporter for backwards compatibility)
    company = filters.ModelMultipleChoiceFilter(
        field_name='exporter',
        queryset=None,  # Will be set dynamically
        label='Company (multiple)'
    )
    company_id = filters.NumberFilter(field_name='exporter_id')
    company_ids = filters.CharFilter(method='filter_exporter_ids', label='Company IDs (comma-separated)')

    # License date filters
    license_date_from = filters.DateFilter(field_name='license_date', lookup_expr='gte')
    license_date_to = filters.DateFilter(field_name='license_date', lookup_expr='lte')

    # Expiry date filters
    license_expiry_date_from = filters.DateFilter(field_name='license_expiry_date', lookup_expr='gte')
    license_expiry_date_to = filters.DateFilter(field_name='license_expiry_date', lookup_expr='lte')

    # Status filters — flags now live on LicenseFlags (OneToOne, related_name='flags')
    is_active = filters.BooleanFilter(field_name='flags__is_active')
    is_expired = filters.BooleanFilter(field_name='flags__is_expired')
    is_incomplete = filters.BooleanFilter(field_name='flags__is_incomplete')

    # Status special filters
    status = filters.ChoiceFilter(
        method='filter_by_status',
        choices=[
            ('active', 'Active'),
            ('expired', 'Expired'),
            ('expiring_soon', 'Expiring Soon (30 days)'),
            ('incomplete', 'Incomplete'),
        ],
        label='License Status'
    )

    # Balance filters — balance_cif now lives on LicenseBalance (OneToOne, related_name='balance')
    balance_cif_min = filters.NumberFilter(field_name='balance__balance_cif', lookup_expr='gte')
    balance_cif_max = filters.NumberFilter(field_name='balance__balance_cif', lookup_expr='lte')
    has_balance = filters.BooleanFilter(method='filter_has_balance', label='Has Balance > 0')

    # Purchase status
    purchase_status = filters.CharFilter(method='filter_purchase_status', label='Purchase Status')
    purchase_status_ids = filters.CharFilter(method='filter_purchase_status_ids', label='Purchase Status IDs')

    # License number
    license_number = filters.CharFilter(field_name='license_number', lookup_expr='iexact')
    license_number_contains = filters.CharFilter(field_name='license_number', lookup_expr='icontains')

    # Exporter
    exporter = filters.CharFilter(field_name='exporter', lookup_expr='icontains')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Set company queryset dynamically
        from apps.core.models import CompanyModel
        if 'company' in self.filters:
            self.filters['company'].queryset = CompanyModel.objects.all()

    def filter_exporter_ids(self, queryset, name, value):
        """Filter by comma-separated exporter IDs."""
        return _filter_csv_ids(queryset, 'exporter_id', value)

    def filter_by_status(self, queryset, name, value):
        """Filter by license status."""
        if value == 'active':
            return queryset.filter(flags__is_active=True, flags__is_expired=False)
        elif value == 'expired':
            return queryset.filter(Q(flags__is_expired=True) | Q(license_expiry_date__lt=date.today()))
        elif value == 'expiring_soon':
            today = date.today()
            thirty_days = today + timedelta(days=EXPIRING_SOON_DAYS)
            return queryset.filter(
                flags__is_active=True,
                license_expiry_date__gte=today,
                license_expiry_date__lte=thirty_days
            )
        elif value == 'incomplete':
            return queryset.filter(flags__is_incomplete=True)

        return queryset

    def filter_has_balance(self, queryset, name, value):
        """Filter licenses with live balance > 0 (False: live balance == 0).

        Uses the LIVE financial balance (same batched calculator as the
        balance range filter), not the cached LicenseBalance.balance_cif,
        which goes stale when allotments/trades/BOEs change.
        """
        if value is None:
            return queryset
        from decimal import Decimal
        from apps.license.services.balance_calculator import LicenseBalanceCalculator
        candidate_ids = list(queryset.values_list('id', flat=True))
        live = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(candidate_ids)
        zero = Decimal('0')
        if value:
            matching = [i for i in candidate_ids if live.get(i, zero) > zero]
        else:
            matching = [i for i in candidate_ids if live.get(i, zero) <= zero]
        return queryset.filter(id__in=matching)

    def filter_purchase_status(self, queryset, name, value):
        """Filter by single or comma-separated purchase status IDs or codes."""
        values = _csv_values(value)
        if values:
            # Check if values are numeric IDs or string codes
            if all(v.isdigit() for v in values):
                # Numeric IDs - filter by ID
                ids = [int(v) for v in values]
                return queryset.filter(purchase_status_id__in=ids)
            else:
                # String codes - filter by code
                codes = [v.upper() for v in values]
                return queryset.filter(purchase_status__code__in=codes)
        return queryset

    def filter_purchase_status_ids(self, queryset, name, value):
        """Filter by comma-separated purchase status IDs or codes."""
        values = _csv_values(value)
        if values:
            # Check if values are numeric IDs or string codes
            if all(v.isdigit() for v in values):
                # Numeric IDs - filter by ID
                ids = [int(v) for v in values]
                return queryset.filter(purchase_status_id__in=ids)
            else:
                # String codes - filter by code
                codes = [v.upper() for v in values]
                return queryset.filter(purchase_status__code__in=codes)
        return queryset

    class Meta:
        # is_active / balance_cif moved to LicenseFlags / LicenseBalance sub-tables.
        # They're exposed via the explicitly declared filters above (is_active,
        # balance_cif_min/max); don't auto-introspect them here.
        fields = {
            'id': ['exact'],
            'license_number': ['exact', 'icontains'],
            'exporter__name': ['icontains'],
        }


# ============================================================================
# BOE FilterSets
# ============================================================================

class BOEFilterSet(BaseFilterSet):
    """
    FilterSet for Bill of Entry model.
    """

    # BOE date filters
    bill_of_entry_date_from = filters.DateFilter(field_name='bill_of_entry_date', lookup_expr='gte')
    bill_of_entry_date_to = filters.DateFilter(field_name='bill_of_entry_date', lookup_expr='lte')

    # Company and Port filters - use FK field names directly (not _id)
    company = filters.NumberFilter(field_name='company')
    port = filters.NumberFilter(field_name='port')
    company_ids = filters.CharFilter(method='filter_company_ids')

    # BOE number
    bill_of_entry_number = filters.CharFilter(field_name='bill_of_entry_number', lookup_expr='icontains')

    # Recent filter
    recent_days = filters.NumberFilter(method='filter_recent_days', label='Recent Days')

    def filter_company_ids(self, queryset, name, value):
        """Filter by comma-separated company IDs."""
        return _filter_company_ids(queryset, 'company', value)

    def filter_recent_days(self, queryset, name, value):
        """Filter BOEs from last N days."""
        return _filter_recent_days(queryset, 'bill_of_entry_date', value)


# ============================================================================
# Allotment FilterSets
# ============================================================================

class AllotmentFilterSet(BaseFilterSet):
    """
    FilterSet for Allotment model.
    """

    # Allotment date filters
    allotment_date_from = filters.DateFilter(field_name='allotment_date', lookup_expr='gte')
    allotment_date_to = filters.DateFilter(field_name='allotment_date', lookup_expr='lte')

    # Company filter
    company = filters.NumberFilter(field_name='company_id')
    company_ids = filters.CharFilter(method='filter_company_ids')

    # License filter
    license = filters.NumberFilter(field_name='license_id')
    license_number = filters.CharFilter(method='filter_license_number')

    # Approval status
    is_approved = filters.BooleanFilter(field_name='is_approved')

    # Allotment status
    is_allotted = filters.BooleanFilter(field_name='is_allotted')

    # Recent filter
    recent_days = filters.NumberFilter(method='filter_recent_days')

    def filter_company_ids(self, queryset, name, value):
        """Filter by comma-separated company IDs."""
        return _filter_company_ids(queryset, 'company_id', value)

    def filter_license_number(self, queryset, name, value):
        """Filter allotments by license number (searches in nested allotment_details)."""
        values = list(dict.fromkeys(part.strip() for part in (value or '').split(',') if part.strip()))
        if values:
            return queryset.filter(
                allotment_details__item__license__license_number__in=values
            ).distinct()
        return queryset

    def filter_recent_days(self, queryset, name, value):
        """Filter allotments from last N days."""
        return _filter_recent_days(queryset, 'allotment_date', value)


# ============================================================================
# Master Data FilterSets
# ============================================================================

class CompanyFilterSet(BaseFilterSet):
    """FilterSet for Company model."""

    name = filters.CharFilter(field_name='name', lookup_expr='icontains')
    email = filters.CharFilter(field_name='email', lookup_expr='icontains')
    iec = filters.CharFilter(field_name='iec', lookup_expr='icontains')
    is_active = filters.BooleanFilter(field_name='is_active')


class ItemNameFilterSet(BaseFilterSet):
    """FilterSet for ItemName model."""

    name = filters.CharFilter(field_name='name', lookup_expr='icontains')
    is_restricted = filters.BooleanFilter(field_name='is_restricted')
    item_head = filters.NumberFilter(field_name='item_head_id')


class HSCodeFilterSet(BaseFilterSet):
    """FilterSet for HSCode model."""

    hs_code = filters.CharFilter(field_name='hs_code', lookup_expr='icontains')
    description = filters.CharFilter(field_name='description', lookup_expr='icontains')


# ============================================================================
# Report FilterSets
# ============================================================================

class ItemReportFilterSet(filters.FilterSet):
    """
    FilterSet for Item Report with advanced filtering.
    """

    # Item names (multiple)
    item_names = filters.CharFilter(method='filter_item_names', label='Item Name IDs (comma-separated)')

    # Company filters
    company_ids = filters.CharFilter(method='filter_company_ids')
    exclude_company_ids = filters.CharFilter(method='filter_exclude_company_ids')

    # Balance filters
    min_balance = filters.NumberFilter(field_name='available_cif', lookup_expr='gte')
    min_avail_qty = filters.NumberFilter(field_name='available_quantity', lookup_expr='gte')

    # License status
    license_status = filters.ChoiceFilter(
        method='filter_license_status',
        choices=[
            ('active', 'Active'),
            ('expired', 'Expired'),
            ('expiring_soon', 'Expiring Soon'),
            ('all', 'All'),
        ]
    )

    # Restriction status
    is_restricted = filters.BooleanFilter(field_name='is_restricted')

    # Purchase status
    purchase_status = filters.CharFilter(method='filter_purchase_status')

    def filter_item_names(self, queryset, name, value):
        """Filter by comma-separated item name IDs."""
        ids = _csv_ints(value)
        if ids:
            return queryset.filter(items__id__in=ids).distinct()
        return queryset

    def filter_company_ids(self, queryset, name, value):
        """Include only these companies."""
        return _filter_company_ids(queryset, 'license__company_id', value)

    def filter_exclude_company_ids(self, queryset, name, value):
        """Exclude these companies."""
        ids = _csv_ints(value)
        if ids:
            return queryset.exclude(license__company_id__in=ids)
        return queryset

    def filter_license_status(self, queryset, name, value):
        """Filter by license status."""
        if value == 'active':
            return queryset.filter(license__flags__is_active=True, license__flags__is_expired=False)
        elif value == 'expired':
            return queryset.filter(
                Q(license__flags__is_expired=True) |
                Q(license__license_expiry_date__lt=date.today())
            )
        elif value == 'expiring_soon':
            today = date.today()
            thirty_days = today + timedelta(days=EXPIRING_SOON_DAYS)
            return queryset.filter(
                license__flags__is_active=True,
                license__license_expiry_date__gte=today,
                license__license_expiry_date__lte=thirty_days
            )

        return queryset

    def filter_purchase_status(self, queryset, name, value):
        """Filter by purchase status codes (comma-separated)."""
        values = _csv_values(value)
        if values:
            codes = [value.upper() for value in values]
            return queryset.filter(license__purchase_status__code__in=codes)
        return queryset
