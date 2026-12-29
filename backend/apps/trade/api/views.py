# trade/views.py

from rest_framework.decorators import action
from apps.core.utils.exceptions import api_error
from rest_framework.response import Response
from rest_framework import status
from django.http import HttpResponse
from django.db.models import F, Prefetch

from apps.accounts.permissions import TradePermission
from apps.core.views import MasterViewSet
from ..models import IncentiveTradeLine, LicenseTrade, LicenseTradeLine, LicenseTradePayment
from .serializers import (
    LicenseTradeSerializer,
    StandaloneTradePaymentSerializer,
    TradeLineSimpleSerializer,
)
from ..services.trade_service import (
    parse_date_strict,
    get_prefilled_invoice_number,
    build_trade_summary,
    link_trades,
    PartnerTradeNotFound,
    copy_sale_to_purchase,
    copy_purchase_to_sale,
    CounterpartValidationError,
    PairDeletionError,
    unpair_and_delete_trade,
)


# Trade transactions ViewSet
LicenseTradeViewSet = MasterViewSet.create_viewset(
    LicenseTrade,
    LicenseTradeSerializer,
    config={
        "search": [
            "invoice_number",
            "from_company__name",
            "to_company__name",
            "remarks",
            "lines__sr_number__license__license_number",  # DFIA license number
            "incentive_license__license_number",  # Incentive license number (header)
            "incentive_lines__incentive_license__license_number"  # Incentive license number (lines)
        ],
        "filter": {
            "direction": {
                "type": "exact",
                "choices": LicenseTrade.DIR_CHOICES
            },
            "license_type": {
                "type": "exact",
                "choices": LicenseTrade.LICENSE_TYPE_CHOICES
            },
            "from_company": {
                "type": "fk",
                "fk_endpoint": "/masters/companies/",
                "label_field": "name"
            },
            "to_company": {
                "type": "fk",
                "fk_endpoint": "/masters/companies/",
                "label_field": "name"
            },
            "boes": {
                "type": "fk",
                "fk_endpoint": "/bill-of-entries/",
                "label_field": "bill_of_entry_number"
            },
            "incentive_license": {
                "type": "fk",
                "fk_endpoint": "/incentive-licenses/",
                "label_field": "license_number"
            },
            "invoice_date": {
                "type": "date_range"
            }
        },
        "list_display": [
            "direction",
            "license_type",
            "invoice_number",
            "invoice_date",
            "from_company_label",
            "to_company_label",
            "incentive_license",
            "total_amount",
            "paid_or_received",
            "due_amount"
        ],
        "form_fields": [
            "direction",
            "license_type",
            "incentive_license",
            "boes",
            "from_company",
            "to_company",
            "invoice_number",
            "invoice_date",
            "remarks",
            "purchase_invoice_copy"
        ],
        "fk_endpoint_overrides": {
            "from_company": "/masters/companies/",
            "to_company": "/masters/companies/",
            "boes": "/bill-of-entries/",
            "incentive_license": "/incentive-licenses/"
        },
        "nested_list_display": {
            "lines": ["sr_number_label", "mode", "qty_kg", "rate_inr_per_kg", "cif_fc", "exc_rate", "cif_inr", "fob_inr", "pct", "amount_inr"],
            "incentive_lines": ["incentive_license_label", "license_value", "rate_pct", "amount_inr"],
            "payments": ["date", "amount", "note"]
        },
        "nested_field_defs": {
            "lines": {
                "label": "Trade Lines",
                "fields": [
                    {
                        "name": "sr_number",
                        "type": "fk",
                        "label": "SR Number",
                        "fk_endpoint": "/license-items/",
                        "label_field": "label",
                        "required": True
                    },
                    {
                        "name": "sr_number_label",
                        "type": "text",
                        "label": "SR Number",
                        "read_only": True
                    },
                    {
                        "name": "description",
                        "type": "textarea",
                        "label": "Description"
                    },
                    {
                        "name": "hsn_code",
                        "type": "text",
                        "label": "HSN Code",
                        "default": "49070000"
                    },
                    {
                        "name": "mode",
                        "type": "select",
                        "label": "Billing Mode",
                        "choices": LicenseTradeLine.MODE_CHOICES,
                        "required": True
                    },
                    {
                        "name": "qty_kg",
                        "type": "number",
                        "label": "Quantity (KG)",
                        "step": "0.0001"
                    },
                    {
                        "name": "rate_inr_per_kg",
                        "type": "number",
                        "label": "Rate (INR/KG)",
                        "step": "0.001"
                    },
                    {
                        "name": "cif_fc",
                        "type": "number",
                        "label": "CIF (FC)",
                        "step": "0.01"
                    },
                    {
                        "name": "exc_rate",
                        "type": "number",
                        "label": "Exchange Rate",
                        "step": "0.0001"
                    },
                    {
                        "name": "cif_inr",
                        "type": "number",
                        "label": "CIF (INR)",
                        "step": "0.01"
                    },
                    {
                        "name": "fob_inr",
                        "type": "number",
                        "label": "FOB (INR)",
                        "step": "0.01"
                    },
                    {
                        "name": "pct",
                        "type": "number",
                        "label": "Percentage (%)",
                        "step": "0.001"
                    },
                    {
                        "name": "amount_inr",
                        "type": "number",
                        "label": "Amount (INR)",
                        "step": "0.01",
                        "readonly": True
                    }
                ]
            },
            "incentive_lines": {
                "label": "Incentive License Lines",
                "fields": [
                    {
                        "name": "incentive_license",
                        "type": "fk",
                        "label": "Incentive License",
                        "fk_endpoint": "/incentive-licenses/",
                        "label_field": "license_number",
                        "required": True
                    },
                    {
                        "name": "incentive_license_label",
                        "type": "text",
                        "label": "License",
                        "read_only": True
                    },
                    {
                        "name": "license_value",
                        "type": "number",
                        "label": "License Value (INR)",
                        "step": "0.01",
                        "required": True
                    },
                    {
                        "name": "rate_pct",
                        "type": "number",
                        "label": "Rate (%)",
                        "step": "0.001",
                        "required": True
                    },
                    {
                        "name": "amount_inr",
                        "type": "number",
                        "label": "Amount (INR)",
                        "step": "0.01",
                        "readonly": True
                    }
                ]
            },
            "payments": {
                "label": "Payments",
                "fields": [
                    {
                        "name": "date",
                        "type": "date",
                        "label": "Payment Date",
                        "required": True
                    },
                    {
                        "name": "amount",
                        "type": "number",
                        "label": "Amount (INR)",
                        "step": "0.01",
                        "required": True
                    },
                    {
                        "name": "note",
                        "type": "text",
                        "label": "Note"
                    }
                ]
            }
        },
        "ordering": ["-invoice_date"],
        # DRF validates query parameters without their leading sort direction.
        # Keep the accepted fields unsigned so
        # ?ordering=-invoice_date is honoured.
        "ordering_fields": ["invoice_date"],
    }
)

# Add permission classes
LicenseTradeViewSet.permission_classes = [TradePermission]


# Add custom actions to TradeViewSet
class EnhancedLicenseTradeViewSet(LicenseTradeViewSet):
    @action(detail=False, methods=['get'], url_path='sales-classification-review')
    def sales_classification_review(self, request):
        """Review payload is deliberately explicit; UNKNOWN is never inferred."""
        from ..services.sale_classification_review import review_rows
        return Response({'results': list(review_rows())})

    @action(detail=False, methods=['get'], url_path='sales-classification-review/export')
    def export_sales_classification_review(self, request):
        import csv
        from ..services.sale_classification_review import review_rows
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="unknown-sales-classification.csv"'
        fields = ['sale_id', 'licence_id', 'licence_number', 'invoice_number', 'seller', 'buyer', 'relationship_summary', 'decision', 'reason', 'provenance', 'finalized_status']
        writer = csv.DictWriter(response, fieldnames=fields, extrasaction='ignore'); writer.writeheader()
        writer.writerows(review_rows())
        return response

    @action(detail=False, methods=['post'], url_path='sales-classification-review/import')
    def import_sales_classification_review(self, request):
        from ..services.sale_classification_review import import_rows
        upload = request.FILES.get('file')
        if not upload:
            return Response({'error': 'CSV file is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            count = import_rows(upload, request.user)
        except (ValueError, UnicodeDecodeError) as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'applied': count})

    @action(detail=True, methods=['post'], url_path='sales-classification-review')
    def decide_sales_classification(self, request, pk=None):
        from ..services.sale_classification_review import apply_decision
        try:
            trade, licences = apply_decision(sale_id=pk, decision=str(request.data.get('decision') or '').strip(),
                reason=str(request.data.get('reason') or '').strip(), provenance=str(request.data.get('provenance') or '').strip(), user=request.user)
        except LicenseTrade.DoesNotExist:
            return Response({'error': 'Sale not found.'}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'sale_id': trade.pk, 'status': trade.final_party_status, 'affected_licence_ids': licences})

    @action(detail=True, methods=['post'], url_path='resolve-final-party')
    def resolve_final_party(self, request, pk=None):
        """Authorised, auditable resolution for graph-incomplete SALE records."""
        trade = self.get_object()
        if trade.direction != LicenseTrade.DIR_SALE:
            return Response({'error': 'Only SALE trades can be resolved.'}, status=status.HTTP_400_BAD_REQUEST)
        resolution_note = str(request.data.get('resolution_note') or '').strip()
        final_party_id = request.data.get('final_party_id')
        if not resolution_note:
            return Response({'error': 'resolution_note is required for an auditable resolution.'}, status=status.HTTP_400_BAD_REQUEST)
        if final_party_id is None:
            trade.final_party_status = LicenseTrade.FINAL_PARTY_UNKNOWN
            trade.final_party = None
            trade.final_party_classification_provenance = 'AUTHORISED_RESOLUTION_UNKNOWN'
        else:
            if str(final_party_id) != str(trade.to_company_id):
                return Response({'error': 'Final party must match the canonical system invoice buyer.'}, status=status.HTTP_400_BAD_REQUEST)
            trade.final_party_status = LicenseTrade.FINAL_PARTY_FINAL
            trade.final_party_id = final_party_id
            trade.final_party_classification_provenance = 'AUTHORISED_RESOLUTION'
        trade.final_party_resolution_note = resolution_note
        trade.full_clean()
        trade.save(update_fields=['final_party_status', 'final_party', 'final_party_classification_provenance', 'final_party_resolution_note', 'updated_on'])
        return Response(LicenseTradeSerializer(trade, context={'request': request}).data)

    # Newest invoice first; undated trades (``invoice_date`` is nullable) sort
    # last instead of Postgres' default NULLS FIRST for DESC, and ``-id`` is a
    # unique tiebreaker so LIMIT/OFFSET pages never repeat or skip trades that
    # share an invoice date.
    enforced_list_ordering = (F("invoice_date").desc(nulls_last=True), "-id")

    def filter_queryset(self, queryset):
        """Keep the operational trade register in newest-invoice order.

        The list is consumed as a bill/invoice register, so client-supplied
        ordering must not move older invoices ahead of newer ones.
        """
        queryset = super().filter_queryset(queryset)
        if self.action == "list":
            return queryset.order_by(*self.enforced_list_ordering)
        return queryset

    def get_permissions(self):
        if self.action == 'generate_transfer_letter':
            from apps.accounts.permissions import TransferLetterPermission
            return [TransferLetterPermission()]
        return super().get_permissions()

    def get_queryset(self):
        qs = super().get_queryset()
        qs = qs.select_related(
            'from_company', 'to_company', 'incentive_license', 'linked_trade', 'counterpart',
            'created_by', 'modified_by',
        )

        # Every nested relation below is represented by LicenseTradeSerializer.
        # Keep these prefetches narrow and relation-aware: the previous
        # ``lines__sr_number__items`` loaded every item-name relation even though
        # the serializer only needs the SR's licence for its label.  More
        # importantly, ``paired_trades`` and payment rows are prefetched so
        # serializer helpers never issue one aggregate/lookup per trade.
        paired_trade_queryset = LicenseTrade.objects.prefetch_related('payments')
        qs = qs.prefetch_related(
            'boes',
            Prefetch('lines', queryset=LicenseTradeLine.objects.select_related('sr_number__license')),
            Prefetch('incentive_lines', queryset=IncentiveTradeLine.objects.select_related('incentive_license')),
            'payments',
            Prefetch('paired_trades', queryset=paired_trade_queryset),
            'linked_trade__payments',
        )
        return qs

    def create(self, request, *args, **kwargs):
        """Override create to log request data"""
        import logging
        logger = logging.getLogger(__name__)

        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("VIEW CREATE called")
            logger.debug("request.data keys: %s", list(request.data.keys()))
            logger.debug("request.content_type: %s", request.content_type)

            if 'lines' in request.data:
                logger.debug("request.data['lines'] type: %s", type(request.data['lines']).__name__)
            else:
                logger.debug("'lines' NOT in request.data")

        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=['get'], url_path='generate-bill-of-supply')
    def generate_bill_of_supply(self, request, pk=None):
        """
        Generate Bill of Supply PDF for SALE transactions.

        Query Parameters:
        - include_signature: Boolean (default: true) - include signature and stamp in PDF
        """
        from django.http import HttpResponse
        from apps.trade.bill_of_supply_pdf import generate_bill_of_supply_pdf

        # Fetch trade with company relationships
        trade = self.get_queryset().select_related('from_company', 'to_company').get(pk=self.kwargs['pk'])

        # Validate that this is a SALE transaction
        if trade.direction != 'SALE':
            return Response(
                {"error": "Bill of Supply can only be generated for SALE transactions"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            # Get query parameter for signature inclusion (default: True)
            include_signature_param = request.query_params.get('include_signature', 'true').lower()
            include_signature = include_signature_param in ['true', '1', 'yes']

            pdf = generate_bill_of_supply_pdf(trade, include_signature=include_signature)

            # Create response
            response = HttpResponse(pdf, content_type='application/pdf')
            sig_suffix = "_with_sign" if include_signature else "_without_sign"
            filename = f"Bill_of_Supply_{trade.invoice_number}_{trade.invoice_date.strftime('%Y%m%d') if trade.invoice_date else 'NA'}{sig_suffix}.pdf"
            response['Content-Disposition'] = f'inline; filename="{filename}"'

            return response

        except Exception as e:
            return Response(
                api_error('Failed to generate PDF', e, __name__),
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['get'], url_path='generate-purchase-invoice')
    def generate_purchase_invoice(self, request, pk=None):
        """
        Generate Purchase Invoice PDF for PURCHASE transactions.

        Query Parameters:
        - include_signature: Boolean (default: true) - include signature and stamp in PDF
        """
        from django.http import HttpResponse
        from apps.trade.purchase_invoice_pdf import generate_purchase_invoice_pdf

        # Fetch trade with company relationships
        trade = self.get_queryset().select_related('from_company', 'to_company').get(pk=self.kwargs['pk'])

        # Validate that this is a PURCHASE transaction
        if trade.direction != 'PURCHASE':
            return Response(
                {"error": "Purchase Invoice can only be generated for PURCHASE transactions"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            # Get query parameter for signature inclusion (default: True)
            include_signature_param = request.query_params.get('include_signature', 'true').lower()
            include_signature = include_signature_param in ['true', '1', 'yes']

            pdf = generate_purchase_invoice_pdf(trade, include_signature=include_signature)

            # Create response
            response = HttpResponse(pdf, content_type='application/pdf')
            sig_suffix = "_with_sign" if include_signature else "_without_sign"
            filename = f"Purchase_Invoice_{trade.invoice_number}_{trade.invoice_date.strftime('%Y%m%d') if trade.invoice_date else 'NA'}{sig_suffix}.pdf"
            response['Content-Disposition'] = f'inline; filename="{filename}"'

            return response

        except Exception as e:
            return Response(
                api_error('Failed to generate PDF', e, __name__),
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'], url_path='prefill-invoice-number')
    def prefill_invoice_number(self, request):
        """
        Generate next invoice number based on direction, company, and invoice date.

        Query Parameters:
        - direction: 'PURCHASE', 'SALE', 'COMMISSION_PURCHASE', or 'COMMISSION_SALE' (required)
        - company_id: Company ID (required)
        - invoice_date: Invoice date in YYYY-MM-DD format (optional, defaults to today)

        Returns:
        - invoice_number: Generated invoice number in format:
          PURCHASE: P-PREFIX/YYYY-YY/NNNN
          SALE: PREFIX/YYYY-YY/NNNN
          COMMISSION_PURCHASE: COM-P-PREFIX/YYYY-YY/NNNN
          COMMISSION_SALE: COM-PREFIX/YYYY-YY/NNNN
        """
        from apps.core.models import CompanyModel

        direction = request.query_params.get('direction')
        company_id = request.query_params.get('company_id')
        invoice_date_str = request.query_params.get('invoice_date')

        # Validate required parameters
        if not direction:
            return Response(
                {"error": "direction is required (PURCHASE, SALE, COMMISSION_PURCHASE, or COMMISSION_SALE)"},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not company_id:
            return Response(
                {"error": "company_id is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Parse invoice_date string to date object (strict ISO format only)
        invoice_date = None
        if invoice_date_str:
            try:
                invoice_date = parse_date_strict(invoice_date_str)
            except ValueError as e:
                return Response(
                    {"error": str(e)},
                    status=status.HTTP_400_BAD_REQUEST
                )

        try:
            invoice_number = get_prefilled_invoice_number(
                direction=direction,
                company_id=int(company_id),
                invoice_date=invoice_date,
            )
            return Response({"invoice_number": invoice_number})
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except CompanyModel.DoesNotExist:
            return Response(
                {"error": "Company not found"},
                status=status.HTTP_404_NOT_FOUND
            )

    @action(detail=True, methods=['get'])
    def summary(self, request, pk=None):
        """Get trade summary with computed fields"""
        trade = self.get_object()
        return Response(build_trade_summary(trade))

    @action(detail=True, methods=['post'], url_path='link-trade')
    def link_trade(self, request, pk=None):
        """
        Bidirectionally link two trades.
        POST body: {"partner_id": <int>}  — set link on both trades.
        POST body: {"partner_id": null}   — clear link on both trades.
        """
        trade = self.get_object()
        partner_id = request.data.get('partner_id')

        try:
            updated_trade = link_trades(
                trade_pk=trade.pk,
                partner_pk=int(partner_id) if partner_id is not None else None,
            )
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except PartnerTradeNotFound as e:
            return Response({"error": str(e)}, status=status.HTTP_404_NOT_FOUND)

        return Response(LicenseTradeSerializer(updated_trade, context={'request': request}).data)

    def _counterpart_payload(self, source, counterpart, created):
        return {
            'created': created,
            'source': {'id': source.id, 'type': source.direction.lower(), 'number': source.invoice_number},
            'counterpart': {
                'id': counterpart.id, 'type': counterpart.direction.lower(),
                'number': counterpart.invoice_number,
                'url': f'/api/trade/trades/{counterpart.id}/',
            },
            'pair_uuid': str(source.transaction_pair_uuid or counterpart.transaction_pair_uuid),
            'totals_match': source.total_amount == counterpart.total_amount,
            'lines_match': source.lines.count() == counterpart.lines.count() and source.incentive_lines.count() == counterpart.incentive_lines.count(),
        }

    @action(detail=True, methods=['post'], url_path='copy-to-purchase')
    def copy_to_purchase(self, request, pk=None):
        try:
            source, counterpart, created = copy_sale_to_purchase(int(pk), request.user)
        except LicenseTrade.DoesNotExist:
            return Response({'error': 'Sale not found.'}, status=status.HTTP_404_NOT_FOUND)
        except CounterpartValidationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self._counterpart_payload(source, counterpart, created), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='copy-to-sale')
    def copy_to_sale(self, request, pk=None):
        try:
            source, counterpart, created = copy_purchase_to_sale(int(pk), request.user)
        except LicenseTrade.DoesNotExist:
            return Response({'error': 'Purchase not found.'}, status=status.HTTP_404_NOT_FOUND)
        except CounterpartValidationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self._counterpart_payload(source, counterpart, created), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='unpair-and-delete')
    def unpair_and_delete(self, request, pk=None):
        """Delete this trade and unlink its counterpart, which stays as a standalone trade.

        The only supported way to remove a paired trade; a plain DELETE is refused.
        """
        trade = self.get_object()
        if self._mds_active(LicenseTrade):
            return Response(
                {'error': 'Trade deletes are not routed through MDS; this action is unavailable.'},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            deleted_id, kept_id, audit_id = unpair_and_delete_trade(trade.id, request.user)
        except PairDeletionError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {'deleted': True, 'deleted_id': deleted_id, 'kept_counterpart_id': kept_id, 'audit_id': audit_id},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['get'])
    def counterpart(self, request, pk=None):
        trade = self.get_object()
        if not trade.counterpart_id:
            return Response({'error': 'No counterpart has been created.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(self._counterpart_payload(trade, trade.counterpart, False))

    @action(detail=True, methods=['post'], url_path='generate-transfer-letter')
    def generate_transfer_letter(self, request, pk=None):
        """
        Generate transfer letter for Trade transaction.

        Required in request.data:
        - template_id: ID of the TransferLetterModel template to use
        - company_name: (optional) Company name override
        - address_line1: (optional) Address line 1 override
        - address_line2: (optional) Address line 2 override
        - include_license_copy: (optional) Boolean, default True
        - selected_items: (optional) List of line IDs to include
        - cif_edits: (optional) Dict of line_id -> edited CIF value
        """
        from apps.core.utils.transfer_letter import generate_transfer_letter_generic

        trade = self.get_object()
        return generate_transfer_letter_generic(trade, request, instance_type='trade')


# Override the auto-generated viewset
LicenseTradeViewSet = EnhancedLicenseTradeViewSet


# Simple ViewSets for nested models (optional, for direct access)
TradeLineViewSet = MasterViewSet.create_viewset(
    LicenseTradeLine,
    TradeLineSimpleSerializer,
    config={
        "search": ["description"],
        "filter": {
            "trade": {
                "type": "fk",
                "fk_endpoint": "/trade/trades/",
                "label_field": "invoice_number"
            },
            "mode": {
                "type": "exact",
                "choices": LicenseTradeLine.MODE_CHOICES
            }
        },
        "list_display": [
            "id",
            "trade__invoice_number",
            "mode",
            "qty_kg",
            "amount_inr"
        ],
        "ordering": ["trade", "id"]
    }
)
TradeLineViewSet.permission_classes = [TradePermission]


TradePaymentViewSet = MasterViewSet.create_viewset(
    LicenseTradePayment,
    StandaloneTradePaymentSerializer,
    config={
        "search": ["note"],
        "filter": {
            "trade": {
                "type": "fk",
                "fk_endpoint": "/trade/trades/",
                "label_field": "invoice_number"
            },
            "date": {
                "type": "date_range"
            }
        },
        "list_display": [
            "id",
            "trade__invoice_number",
            "date",
            "amount",
            "note"
        ],
        "ordering": ["-date", "-id"]
    }
)
TradePaymentViewSet.permission_classes = [TradePermission]
