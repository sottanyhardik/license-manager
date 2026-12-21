from django_filters import rest_framework as filters
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IncentiveLicensePermission
from apps.core.views.master_view import MasterViewSet
from apps.core.views.views import enhance_config_with_fk
from apps.incentives import services as incentive_services
from apps.incentives.models import ScripLedgerEntry
from apps.license.models import IncentiveLicense
from apps.license.serializers import IncentiveLicenseSerializer


class IncentiveLicenseFilter(filters.FilterSet):
    """Custom filter for sold status - uses the cached sold_status field"""
    sold_status = filters.ChoiceFilter(
        choices=[
            ('NO', 'No'),
            ('YES', 'Yes'),
            ('PARTIAL', 'Partial'),
        ],
        field_name='sold_status',
        label='Sold Status'
    )

    class Meta:
        model = IncentiveLicense
        fields = ['sold_status']


# Create IncentiveLicense ViewSet using MasterViewSet with proper FK enhancement
class IncentiveLicenseViewSetClass(MasterViewSet):
    """Custom ViewSet for IncentiveLicense with sold status filtering"""
    permission_classes = [IncentiveLicensePermission]
    filterset_class = IncentiveLicenseFilter

    def get_queryset(self):
        """Return all incentive licenses without default filtering"""
        queryset = super().get_queryset()
        queryset = queryset.select_related('exporter', 'port_code')
        return queryset

    @action(detail=True, methods=['get'], url_path='ledger')
    def ledger(self, request, pk=None):
        """Read-only append-only ledger entries for this incentive scrip."""
        scrip = self.get_object()
        entries = (ScripLedgerEntry.objects.filter(scrip=scrip)
                   .select_related('created_by', 'reverses')
                   .order_by('effective_date', 'id',))
        data = [{
            'id': e.id,
            'entry_type': e.entry_type,
            'amount': str(e.amount),
            'effective_date': e.effective_date,
            'idempotency_key': e.idempotency_key,
            'reference': e.reference,
            'reverses_id': e.reverses_id,
            'note': e.note,
            'created_by': getattr(e.created_by, 'username', None),
            'created_at': e.created_at,
        } for e in entries]
        return Response({
            'scrip_id': scrip.pk,
            'license_number': scrip.license_number,
            'license_type': scrip.license_type,
            'stored_balance_value': str(scrip.balance_value),
            'ledger_balance': str(incentive_services.balance(scrip.pk)),
            'drift': str(incentive_services.drift(scrip)),
            'entry_count': len(data),
            'entries': data,
        })


IncentiveLicenseViewSet = IncentiveLicenseViewSetClass.create_viewset(
    model=IncentiveLicense,
    serializer=IncentiveLicenseSerializer,
    config=enhance_config_with_fk(
        IncentiveLicense,
        {
            'search': ['license_number', 'exporter__name'],
            'filter': {
                'license_type': {
                    'type': 'choice',
                    'choices': [
                        ('RODTEP', 'RODTEP'),
                        ('ROSTL', 'ROSTL'),
                        ('MEIS', 'MEIS'),
                        ('SEIS', 'SEIS'),
                    ]
                },
                'exporter': {'type': 'fk'},
                'port_code': {'type': 'fk'},
                'is_active': {'type': 'exact'},
                'license_date': {'type': 'date_range'},
                'sold_status': {
                    'type': 'button_group',
                    'choices': [
                        ('', 'All'),
                        ('YES', 'Yes'),
                        ('NO', 'No'),
                        ('PARTIAL', 'Partial'),
                    ]
                },
            },
            'list_display': [
                'id',
                'license_type',
                'license_number',
                'license_date',
                'license_expiry_date',
                'exporter__name',
                'port_code__name',
                'license_value',
                'sold_value',
                'balance_value',
                'sold_status',
                'is_active',
            ],
            'form_fields': [
                'license_type',
                'license_number',
                'license_date',
                'license_expiry_date',
                'exporter',
                'port_code',
                'license_value',
                'is_active',
                'notes',
            ],
            'ordering': ['-license_date', 'license_number'],
            'field_meta': {
                'license_type': {
                    'type': 'select',
                    'label': 'License Type',
                    'required': True,
                    'choices': [
                        ('RODTEP', 'RODTEP'),
                        ('ROSTL', 'ROSTL'),
                        ('MEIS', 'MEIS'),
                        ('SEIS', 'SEIS'),
                    ]
                },
                'license_number': {
                    'type': 'text',
                    'label': 'License Number',
                    'required': True,
                },
                'license_date': {
                    'type': 'date',
                    'label': 'License Date',
                    'required': True,
                },
                'license_expiry_date': {
                    'type': 'date',
                    'label': 'License Expiry Date',
                    'required': False,
                    'readonly': True,
                    'help_text': 'Auto-calculated as 2 years from license date'
                },
                'license_value': {
                    'type': 'number',
                    'label': 'License Value (INR)',
                    'required': True,
                    'step': '0.01',
                },
                'port_code': {
                    'type': 'fk',
                    'label': 'Port Code',
                    'required': False,
                    'default': 513,  # INNSA1 - NHAVA SHEVA SEA
                    'fk_endpoint': '/api/masters/ports/',
                },
                'is_active': {
                    'type': 'checkbox',
                    'label': 'Active',
                    'required': False,
                    'default': True,
                },
                'notes': {
                    'type': 'textarea',
                    'label': 'Notes',
                    'required': False,
                },
                'sold_status': {
                    'type': 'button_group',
                    'label': 'Sold Status',
                    'required': False,
                    'choices': [
                        ('', 'All'),
                        ('YES', 'Yes'),
                        ('NO', 'No'),
                        ('PARTIAL', 'Partial'),
                    ]
                },
            },
            'fk_endpoint_overrides': {
                'exporter': '/api/masters/companies/',
                'port_code': '/api/masters/ports/',
            },
            'label_field_overrides': {
                'exporter': 'name',
                'port_code': 'name',
            },
        }
    )
)
