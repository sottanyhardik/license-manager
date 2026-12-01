# allotment/views_export.py
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from io import BytesIO

from django.http import HttpResponse
from rest_framework.decorators import action

from apps.allotment.services.transfer_status import format_transfer_status, latest_transfer
from apps.core.exporters.excel.cell_formats import (
    AMOUNT_FORMAT,
    QUANTITY_FORMAT,
    finalize_workbook,
    sum_formula,
    sumif_label_formula,
    write_date,
    write_number,
    write_text,
)
from apps.core.models import ExchangeRateModel
from apps.core.utils.date_utils import format_date

try:
    import openpyxl
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

try:
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import Table, TableStyle, Paragraph
    from reportlab.lib.enums import TA_CENTER
    from apps.core.utils.pdf_utils import create_pdf_exporter

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

EXPORT_FORMAT_PDF = 'pdf'
EXPORT_FORMAT_XLSX = 'xlsx'
SUPPORTED_EXPORT_FORMATS = {EXPORT_FORMAT_PDF, EXPORT_FORMAT_XLSX}
DEFAULT_EXCHANGE_RATE = Decimal('89.5')


def _text_response(message, status_code):
    return HttpResponse(message, status=status_code, content_type='text/plain; charset=utf-8')


def _sum_of_rows(column, rows):
    """Grand total as a live formula summing only the given sub-total rows.

    Uses SUMIF on the sub-total label ("Total Quantity", column C) over this company's
    span (first..last sub-total row), so the formula length is constant (no Excel
    8,192-char / 255-argument limit) and other companies' rows are excluded.
    """
    if not rows:
        return 0
    return sumif_label_formula(3, "Total Quantity", column, min(rows), max(rows))


def _decimal_or_default(value, default=Decimal('0')):
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (ArithmeticError, TypeError, ValueError):
        return default


def add_grouped_export_action(viewset_class):
    """
    Decorator to add grouped export functionality to AllotmentViewSet
    """

    @action(detail=False, methods=['get'], url_path='download')
    def download_grouped_export(self, request):
        """
        Export allotments grouped by company and item name.
        Query params:
            - type: 'AT' for allotment (default), 'TL' for transfer letter
            - export: 'pdf' or 'xlsx' (from query params, e.g., _export=pdf)
            - company: filter by company ID
            - item_name: filter by item name
            - is_boe: filter by is_boe status
        """
        export_type = (request.query_params.get('type') or 'AT').strip().upper()
        export_format = (request.query_params.get('_export') or EXPORT_FORMAT_PDF).strip().lower()
        if export_format not in SUPPORTED_EXPORT_FORMATS:
            return _text_response("Invalid export format. Use 'pdf' or 'xlsx'.", 400)

        # Get filtered queryset
        queryset = self.filter_queryset(self.get_queryset())

        # Filter only allotments with details and order by company, item, port
        # Use distinct() without parameters to avoid duplication from prefetch_related
        queryset = queryset.filter(
            allotment_details__isnull=False
        ).select_related(
            'company',
            'port',
        ).prefetch_related(
            'allotment_details__item',
            'allotment_details__item__license',
            'allotment_details__item__license__exporter',
            'allotment_details__item__license__port',
        ).distinct().order_by(
            'company__name', 'item_name', 'port__code'
        )

        if export_format == EXPORT_FORMAT_PDF:
            return self._export_grouped_pdf(queryset, export_type)
        return self._export_grouped_xlsx(queryset, export_type)

    def _export_grouped_pdf(self, queryset, export_type):
        """Export grouped allotments to PDF"""
        if not REPORTLAB_AVAILABLE:
            return _text_response("PDF export not available", 503)

        def shorten_exporter(name, max_words=2):
            if not name or name == '--':
                return name or '--'
            words = name.split()
            if len(words) <= max_words:
                return name
            return ' '.join(words[:max_words]) + '…'

        # Group data
        grouped_data = self._group_allotments(queryset)

        # Get active exchange rate
        active_rate = ExchangeRateModel.get_active_rate()

        # Create PDF exporter
        pdf_exporter = create_pdf_exporter(
            title="Allotment Report",
            filename_prefix="Pending_Allotments",
            orientation='landscape'
        )

        # Create PDF response - inline display for new tab
        response = HttpResponse(content_type='application/pdf')
        today = datetime.now().strftime('%d-%m-%Y')
        filename = f'Allotment Report - {today}.pdf'
        response['Content-Disposition'] = f'inline; filename="{filename}"'

        buffer = BytesIO()
        doc = pdf_exporter.create_document(buffer)

        elements = []

        # Calculate totals
        total_usd = sum(item['value'] for company in grouped_data.values()
                        for ports in company.values()
                        for items in ports.values()
                        for item in items)

        # Create header section with title on left and exchange rate on right
        if active_rate:
            # Exchange rate mini table
            exchange_rate_data = [
                ['Exch. Rate', f"{active_rate.date.strftime('%d-%m-%Y')}"],
                ['USD', f"{active_rate.usd}"],
                ['EUR', f"{active_rate.euro}"],
                ['GBP', f"{active_rate.pound_sterling}"],
                ['CNY', f"{active_rate.chinese_yuan}"]
            ]

            exchange_table = Table(exchange_rate_data, colWidths=[0.8*inch, 0.8*inch])
            exchange_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), pdf_exporter.HEADER_BG),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 9),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))

            # Create title section
            title_para = Paragraph("Allotment Report", pdf_exporter.title_style)
            subtitle_para = Paragraph(f"Total USD $: {pdf_exporter.format_number(total_usd)}", pdf_exporter.subtitle_style)
            timestamp_text = f"Generated on: {datetime.now().strftime('%d-%m-%Y %H:%M')}"
            timestamp_style = ParagraphStyle(
                'Timestamp',
                parent=pdf_exporter.styles['Normal'],
                fontSize=14,
                textColor=colors.grey,
                alignment=TA_CENTER,
                spaceAfter=16
            )
            timestamp_para = Paragraph(timestamp_text, timestamp_style)

            # Create a layout table with title on left and exchange rate on right
            header_layout = Table(
                [[title_para, exchange_table]],
                colWidths=[7.5*inch, 1.8*inch]
            )
            header_layout.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('ALIGN', (0, 0), (0, 0), 'LEFT'),
                ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
            ]))

            elements.append(header_layout)
            elements.append(subtitle_para)
            elements.append(timestamp_para)
        else:
            # No exchange rate, use standard title
            subtitle = f"Total USD $: {pdf_exporter.format_number(total_usd)}"
            pdf_exporter.add_title(elements, subtitle=subtitle)

        # Process each company
        for company_name, items_dict in grouped_data.items():
            # Company header
            pdf_exporter.add_company_header(elements, company_name)

            # Track company totals
            company_total_qty = 0
            company_total_value = 0
            company_total_inr = 0

            # Process each item within company
            for item_name_key, ports_dict in items_dict.items():
                # Get the actual item name from first allotment for display
                first_allot = next(iter(next(iter(ports_dict.values())))) if ports_dict else None
                display_item_name = first_allot[
                    'item_name'] if first_allot and 'item_name' in first_allot else item_name_key

                # Item subheader (optional, can be styled differently)
                if len(items_dict) > 1:  # Only show if multiple items
                    pdf_exporter.add_section_header(elements, f"Item: {display_item_name}")

                # Process each port within item
                for _port_code, allotments in ports_dict.items():
                    # 17 columns — full landscape A4 (~11.35" usable).
                    # DFIA CIF removed; Exporter added (shows 2-word truncation).
                    table_data = [[
                        'Sr No', 'Allotment\nDate', 'Port',
                        'Qty\n(KGS)', 'Unit\nPrice ($)', 'Value\n($)', 'Exch.\nRate',
                        'Item Name', 'Invoice', 'ETA',
                        'DFIA No.', 'Exporter', 'DFIA Date', 'DFIA Port', 'Item\nSr.',
                        'DFIA\nQty.', 'DFIA $.'
                    ]]

                    # 17 col_widths, total = 11.35"
                    col_widths = [
                        0.27 * inch,  # Sr No
                        0.80 * inch,  # Allotment Date
                        0.54 * inch,  # Port
                        0.50 * inch,  # Qty (KGS)
                        0.45 * inch,  # Unit Price ($)
                        0.75 * inch,  # Value ($)
                        0.45 * inch,  # Exchange Rate
                        1.60 * inch,  # Item Name
                        0.45 * inch,  # Invoice
                        0.55 * inch,  # ETA
                        1.05 * inch,  # DFIA No.
                        0.80 * inch,  # Exporter
                        0.65 * inch,  # DFIA Date
                        0.54 * inch,  # DFIA Port
                        0.32 * inch,  # Item Sr.
                        0.65 * inch,  # DFIA Qty.
                        0.98 * inch,  # DFIA $.
                    ]  # total = 11.35"

                    sr_no = 1
                    item_total_qty = 0
                    item_total_value = 0
                    item_total_inr = 0
                    dfia_subtotal_rows = []

                    for allot in allotments:
                        allot_cif_inr = allot['value'] * allot.get('exchange_rate', DEFAULT_EXCHANGE_RATE)

                        for idx, detail in enumerate(allot['details']):
                            item_name_text = allot.get('item_name', display_item_name)
                            invoice_text = allot['invoice']

                            if idx == 0:
                                # First DFIA detail row — 17 columns
                                table_data.append([
                                    sr_no,
                                    allot['date'],
                                    allot['port'],
                                    pdf_exporter.format_number(allot['quantity'], decimals=0),
                                    pdf_exporter.format_number(allot['unit_price']),
                                    pdf_exporter.format_number(allot['value']),
                                    pdf_exporter.format_number(allot.get('exchange_rate', DEFAULT_EXCHANGE_RATE)),
                                    item_name_text,
                                    invoice_text,
                                    allot['eta'],
                                    detail['dfia_no'],
                                    shorten_exporter(detail.get('exporter_name', '--')),
                                    detail['dfia_date'],
                                    detail['dfia_port'],
                                    detail['item_sr_no'],
                                    pdf_exporter.format_number(detail['dfia_qty'], decimals=0),
                                    pdf_exporter.format_number(detail['dfia_value']),
                                ])
                                item_total_qty += allot['quantity']
                                item_total_value += allot['value']
                                item_total_inr += allot_cif_inr
                            else:
                                # Subsequent DFIA detail rows — 10 empty leading cols
                                table_data.append([
                                    '', '', '', '', '', '', '', '', '', '',
                                    detail['dfia_no'],
                                    shorten_exporter(detail.get('exporter_name', '--')),
                                    detail['dfia_date'],
                                    detail['dfia_port'],
                                    detail['item_sr_no'],
                                    pdf_exporter.format_number(detail['dfia_qty'], decimals=0),
                                    pdf_exporter.format_number(detail['dfia_value']),
                                ])

                        # Keep every DFIA item line, then make the combined
                        # allocation explicit when this allotment spans more
                        # than one DFIA item.
                        if len(allot['details']) > 1:
                            total_dfia_qty = sum(
                                (_decimal_or_default(detail['dfia_qty']) for detail in allot['details']),
                                Decimal('0'),
                            )
                            total_dfia_value = sum(
                                (_decimal_or_default(detail['dfia_value']) for detail in allot['details']),
                                Decimal('0'),
                            )
                            dfia_subtotal_rows.append(len(table_data))
                            table_data.append([
                                '', '', '', '', '', '', '', '', '', '',
                                'Total DFIA allocation', '', '', '', '',
                                pdf_exporter.format_number(total_dfia_qty, decimals=0),
                                pdf_exporter.format_number(total_dfia_value),
                            ])
                        sr_no += 1

                    # Add to company totals
                    company_total_qty += item_total_qty
                    company_total_value += item_total_value
                    company_total_inr += item_total_inr

                    # Totals row — only columns that exist in this PDF table.
                    # CIF INR has no dedicated column here and must not be
                    # placed under the DFIA $ heading.
                    table_data.append([
                        '', 'Total', '',
                        pdf_exporter.format_number(item_total_qty, decimals=0),
                        '',
                        pdf_exporter.format_number(item_total_value),
                        '', '', '', '', '', '', '', '', '', '',
                        ''
                    ])

                    # col 7 = Item Name, col 10 = DFIA No., col 11 = Exporter — left-align
                    table = pdf_exporter.create_table(table_data, col_widths=col_widths, repeating_rows=1, wrap_text=True, left_align_cols={7, 10, 11})

                    # Right-align numeric cols (0-indexed) for 17-col layout:
                    # Qty(3), UnitPrice(4), Value$(5), ExchRate(6), DFIAQty(15), DFIAVal(16)
                    additional_styles = []
                    for col_idx in [3, 4, 5, 6, 15, 16]:
                        additional_styles.append(
                            ('ALIGN', (col_idx, 1), (col_idx, len(table_data) - 1), 'RIGHT')
                        )

                    # A multi-line allocation gets a dedicated, readable
                    # subtotal band.  The DFIA detail cells are intentionally
                    # spanned, while Qty and DFIA $ remain under their headers.
                    for subtotal_row in dfia_subtotal_rows:
                        additional_styles.extend([
                            ('SPAN', (10, subtotal_row), (14, subtotal_row)),
                            ('BACKGROUND', (10, subtotal_row), (16, subtotal_row), colors.HexColor('#dbeafe')),
                            ('TEXTCOLOR', (10, subtotal_row), (16, subtotal_row), colors.HexColor('#1e3a8a')),
                            ('FONTNAME', (10, subtotal_row), (16, subtotal_row), 'Helvetica-Bold'),
                            ('ALIGN', (10, subtotal_row), (14, subtotal_row), 'LEFT'),
                            ('TOPPADDING', (10, subtotal_row), (16, subtotal_row), 4),
                            ('BOTTOMPADDING', (10, subtotal_row), (16, subtotal_row), 4),
                        ])

                    # Approved rows — light green
                    row_idx = 1
                    for allot in allotments:
                        num_rows = len(allot['details'])
                        if allot.get('is_approved'):
                            for i in range(num_rows):
                                additional_styles.append(
                                    ('BACKGROUND', (0, row_idx + i), (-1, row_idx + i), colors.Color(0.8, 1, 0.8))
                                )
                        row_idx += num_rows

                    # Grand total row — bold + header bg
                    additional_styles.append(('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'))
                    additional_styles.append(('BACKGROUND', (0, -1), (-1, -1), pdf_exporter.HEADER_BG))

                    table.setStyle(TableStyle(additional_styles))
                    elements.append(table)
                    pdf_exporter.add_spacer(elements, 0.15)

            # Add grand total after all items
            summary_data = [[
                'Grand Total:',
                f"Qty: {pdf_exporter.format_number(company_total_qty, decimals=0)} KGS",
                f"Value (USD): ${pdf_exporter.format_number(company_total_value)}",
                f"Total CIF INR: {pdf_exporter.format_number(company_total_inr)}"
            ]]
            company_total_table = pdf_exporter.create_summary_table(summary_data)
            elements.append(company_total_table)
            pdf_exporter.add_spacer(elements, 0.2)

        doc.build(elements)
        pdf = buffer.getvalue()
        buffer.close()
        response.write(pdf)

        return response

    def _export_grouped_xlsx(self, queryset, export_type):
        """Export grouped allotments to Excel"""
        if not OPENPYXL_AVAILABLE:
            return _text_response("Excel export not available", 503)

        # Group data
        grouped_data = self._group_allotments(queryset, include_transfer_status=True)

        # Get active exchange rate
        active_rate = ExchangeRateModel.get_active_rate()

        # Create workbook
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Allotment Report"

        # Styles
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        row = 1

        # Title
        ws.merge_cells(f'A{row}:O{row}')
        cell = ws[f'A{row}']
        cell.value = "Allotment Report"
        cell.font = Font(bold=True, size=16)
        cell.alignment = Alignment(horizontal='center')
        row += 1

        # Total and date
        total_usd = sum(item['value'] for company in grouped_data.values()
                        for ports in company.values()
                        for items in ports.values()
                        for item in items)
        ws.merge_cells(f'A{row}:Q{row}')
        cell = ws[f'A{row}']
        cell.value = f"Total USD $: {total_usd:,.2f}    {datetime.now().strftime('%d-%m-%Y')}"
        cell.alignment = Alignment(horizontal='center')
        row += 1

        # Exchange rate info
        if active_rate:
            ws.merge_cells(f'A{row}:Q{row}')
            cell = ws[f'A{row}']
            cell.value = f"Exchange Rate (as of {active_rate.date.strftime('%d-%m-%Y')}): USD {active_rate.usd} | EUR {active_rate.euro} | GBP {active_rate.pound_sterling} | CNY {active_rate.chinese_yuan}"
            cell.alignment = Alignment(horizontal='center')
            cell.font = Font(italic=True, size=14)
        row += 2

        # Process each company
        for company_name, items_dict in grouped_data.items():
            # Company header
            ws.merge_cells(f'A{row}:Q{row}')
            cell = ws[f'A{row}']
            cell.value = company_name
            cell.font = Font(bold=True, size=14)
            row += 1

            # Rows holding each item/port total (the grand total sums only these,
            # so nothing is double counted).
            item_total_rows = []

            # Process each item within company
            for item_name_key, ports_dict in items_dict.items():
                # Get the actual item name from first allotment for display
                first_allot = next(iter(next(iter(ports_dict.values())))) if ports_dict else None
                display_item_name = first_allot[
                    'item_name'] if first_allot and 'item_name' in first_allot else item_name_key

                # Item subheader (optional)
                if len(items_dict) > 1:  # Only show if multiple items
                    ws.merge_cells(f'A{row}:Q{row}')
                    cell = ws[f'A{row}']
                    cell.value = f"Item: {display_item_name}"
                    cell.font = Font(bold=True, size=14, italic=True)
                    row += 1

                # Process each port within item
                for _port_code, allotments in ports_dict.items():
                    # Table headers - allotment info + Approved + license subheader
                    main_headers = ['Sr No', 'Allotment Date', 'Port', 'Quantity (KGS)',
                                    'Unit Price ($)', 'Value ($)', 'Total CIF INR', 'Item Name', 'Invoice', 'ETA', 'Approved']
                    # 'DFIA CIF' column removed (matches the PDF export and the
                    # detail dict, which no longer carries dfia_cif).
                    license_headers = ['DFIA No.', 'DFIA Date', 'DFIA Port', 'Item Sr. NO.', 'DFIA Qty.', 'DFIA $.', 'Transfer Status']

                    # Write main headers
                    for col_idx, header in enumerate(main_headers, 1):
                        cell = ws.cell(row=row, column=col_idx, value=header)
                        cell.font = header_font
                        cell.fill = header_fill
                        cell.alignment = Alignment(horizontal='center')
                        cell.border = border

                    # Merge cells for "DFIA Licenses" header
                    start_col = len(main_headers) + 1
                    end_col = start_col + len(license_headers) - 1
                    ws.merge_cells(start_row=row, start_column=start_col, end_row=row, end_column=end_col)
                    cell = ws.cell(row=row, column=start_col, value='DFIA Licenses')
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = Alignment(horizontal='center')
                    cell.border = border
                    row += 1

                    # Write license sub-headers
                    for col_idx, header in enumerate(license_headers, start_col):
                        cell = ws.cell(row=row, column=col_idx, value=header)
                        cell.font = Font(bold=True, size=14)
                        cell.fill = PatternFill(start_color='E0E0E0', end_color='E0E0E0', fill_type='solid')
                        cell.alignment = Alignment(horizontal='center')
                        cell.border = border
                    row += 1

                    sr_no = 1
                    first_data_row = row

                    for allot in allotments:
                        start_row_for_allot = row
                        allot_cif_inr = allot['value'] * allot.get('exchange_rate', DEFAULT_EXCHANGE_RATE)

                        # Write allotment data (will be merged vertically if multiple licenses) - added Approved
                        allot_data = [
                            sr_no,
                            allot['date'],
                            allot['port'],
                            allot['quantity'],  # raw Decimal so the SUM totals are exact
                            allot['unit_price'],
                            allot['value'],
                            allot_cif_inr,
                            allot.get('item_name', display_item_name),
                            allot['invoice'],
                            allot['eta'],
                            '✓' if allot.get('is_approved') else ''
                        ]

                        # Write license details (one row per license)
                        for detail_idx, detail in enumerate(allot['details']):
                            # Write allotment data only in first row
                            if detail_idx == 0:
                                for col_idx, value in enumerate(allot_data, 1):
                                    cell = ws.cell(row=row, column=col_idx, value=value)
                                    cell.border = border
                                    cell.font = Font(size=12)
                                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                                    if col_idx in (2, 10):  # Allotment Date / ETA: real dates
                                        write_date(cell, value)
                                    elif col_idx == 9:  # Invoice no. is an identifier
                                        write_text(cell, value)
                                    elif col_idx == 4:  # Quantity: real number, 3dp
                                        write_number(cell, value, QUANTITY_FORMAT)
                                    if col_idx in [4, 5, 6, 7]:  # Number columns (added 7 for Total CIF INR)
                                        cell.alignment = Alignment(horizontal='right', vertical='center', wrap_text=True)
                                        if col_idx in [5, 6]:  # USD columns
                                            cell.number_format = '#,##0.00'
                                        elif col_idx == 7:  # INR column
                                            cell.number_format = '₹#,##0.00'

                                    # Apply light green background if approved
                                    if allot.get('is_approved'):
                                        cell.fill = PatternFill(start_color='CCFFCC', end_color='CCFFCC', fill_type='solid')


                            # Write license details
                            license_data = [
                                detail['dfia_no'],
                                detail['dfia_date'],
                                detail['dfia_port'],
                                detail['item_sr_no'],
                                int(detail['dfia_qty']),
                                detail['dfia_value'],
                                detail['transfer_status'],
                            ]

                            for col_idx, value in enumerate(license_data, len(main_headers) + 1):
                                cell = ws.cell(row=row, column=col_idx, value=value)
                                cell.border = border
                                cell.font = Font(size=12)
                                cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                                if col_idx == len(main_headers) + 1:  # DFIA No. is an identifier
                                    write_text(cell, value)
                                elif col_idx == end_col:
                                    write_text(cell, value)
                                elif col_idx == len(main_headers) + 2:  # DFIA Date: real date
                                    write_date(cell, value)
                                if col_idx in [len(main_headers) + 5, len(main_headers) + 6]:  # DFIA Qty, DFIA $.
                                    cell.alignment = Alignment(horizontal='right', vertical='center', wrap_text=True)

                                # Apply light green background if approved
                                if allot.get('is_approved'):
                                    cell.fill = PatternFill(start_color='CCFFCC', end_color='CCFFCC', fill_type='solid')

                            # Give the row enough height to show 2–3 wrapped lines
                            longest = max(
                                (len(str(v)) for v in (list(allot_data) + list(license_data)) if v not in (None, '')),
                                default=0,
                            )
                            target_lines = 3 if longest > 30 else 2
                            ws.row_dimensions[row].height = max(28, target_lines * 16)
                            row += 1

                        # Merge allotment cells vertically if multiple licenses
                        if len(allot['details']) > 1:
                            for col_idx in range(1, len(main_headers) + 1):
                                ws.merge_cells(start_row=start_row_for_allot, start_column=col_idx,
                                               end_row=row - 1, end_column=col_idx)

                            total_dfia_qty = sum(
                                (_decimal_or_default(detail['dfia_qty']) for detail in allot['details']),
                                Decimal('0'),
                            )
                            total_dfia_value = sum(
                                (_decimal_or_default(detail['dfia_value']) for detail in allot['details']),
                                Decimal('0'),
                            )
                            # Merge the blank descriptive cells so the label
                            # never wraps vertically beside the DFIA totals.
                            label_start_col = len(main_headers) + 1
                            label_end_col = len(main_headers) + 4
                            qty_col = label_end_col + 1
                            value_col = label_end_col + 2
                            total_fill = PatternFill(start_color='D9EAF7', end_color='D9EAF7', fill_type='solid')
                            value_fill = PatternFill(start_color='B8D8F0', end_color='B8D8F0', fill_type='solid')
                            ws.merge_cells(
                                start_row=row,
                                start_column=label_start_col,
                                end_row=row,
                                end_column=label_end_col,
                            )

                            label_cell = ws.cell(row=row, column=label_start_col, value='Total DFIA allocation')
                            label_cell.border = border
                            label_cell.fill = total_fill
                            label_cell.font = Font(bold=True, size=12, color='17365D')
                            label_cell.alignment = Alignment(horizontal='left', vertical='center')

                            for col_idx, value, number_format in [
                                (qty_col, total_dfia_qty, '#,##0'),
                                (value_col, total_dfia_value, '#,##0.00'),
                            ]:
                                cell = ws.cell(row=row, column=col_idx, value=value)
                                cell.border = border
                                cell.fill = value_fill
                                cell.font = Font(bold=True, size=12, color='17365D')
                                cell.alignment = Alignment(horizontal='right', vertical='center')
                                cell.number_format = number_format
                            ws.row_dimensions[row].height = 22
                            row += 1

                        sr_no += 1

                    # Live SUM formulas over this table's data rows only (the
                    # total row itself is outside the range).
                    last_data_row = row - 1
                    ws.cell(row=row, column=3, value="Total Quantity").font = Font(bold=True)
                    ws.cell(row=row, column=4, value=sum_formula(4, first_data_row, last_data_row)).font = Font(bold=True)
                    ws.cell(row=row, column=4).number_format = QUANTITY_FORMAT
                    ws.cell(row=row, column=5, value="Total USD $").font = Font(bold=True)
                    ws.cell(row=row, column=6, value=sum_formula(6, first_data_row, last_data_row)).font = Font(bold=True)
                    ws.cell(row=row, column=6).number_format = AMOUNT_FORMAT
                    ws.cell(row=row, column=7, value=sum_formula(7, first_data_row, last_data_row)).font = Font(bold=True)
                    ws.cell(row=row, column=7).number_format = '₹#,##0.00'
                    item_total_rows.append(row)
                    row += 2

            # Add grand total after all items
            ws.merge_cells(f'A{row}:C{row}')
            cell = ws.cell(row=row, column=1, value="Grand Total:")
            cell.font = Font(bold=True, size=14)
            cell.fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
            cell.alignment = Alignment(horizontal='center', vertical='center')

            ws.cell(row=row, column=4, value=_sum_of_rows(4, item_total_rows)).font = Font(bold=True, size=14)
            ws.cell(row=row, column=4).fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
            ws.cell(row=row, column=4).alignment = Alignment(horizontal='center', vertical='center')
            ws.cell(row=row, column=4).number_format = QUANTITY_FORMAT

            ws.cell(row=row, column=5, value="Total USD $:").font = Font(bold=True, size=14)
            ws.cell(row=row, column=5).fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
            ws.cell(row=row, column=5).alignment = Alignment(horizontal='center', vertical='center')

            ws.cell(row=row, column=6, value=_sum_of_rows(6, item_total_rows)).font = Font(bold=True, size=14)
            ws.cell(row=row, column=6).fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
            ws.cell(row=row, column=6).alignment = Alignment(horizontal='center', vertical='center')
            ws.cell(row=row, column=6).number_format = '#,##0.00'

            ws.cell(row=row, column=7, value=_sum_of_rows(7, item_total_rows)).font = Font(bold=True, size=14)
            ws.cell(row=row, column=7).fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
            ws.cell(row=row, column=7).alignment = Alignment(horizontal='center', vertical='center')
            ws.cell(row=row, column=7).number_format = '₹#,##0.00'
            row += 3

        # Size columns with a friendly cap so wide cells wrap to 2–3 lines.
        for column in ws.columns:
            max_length = 0
            column_letter = None
            for cell in column:
                if not hasattr(cell, 'column_letter'):
                    continue
                if column_letter is None:
                    column_letter = cell.column_letter
                if cell.value and len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            if column_letter:
                # Floor 10 (so short headers like "Sr No" stay readable),
                # cap 22 (so long text wraps onto 2–3 lines).
                adjusted_width = max(10, min(max_length + 2, 22))
                ws.column_dimensions[column_letter].width = adjusted_width

        # Save to response
        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        today = datetime.now().strftime('%d-%m-%Y')
        response['Content-Disposition'] = f'attachment; filename="Allotment Report - {today}.xlsx"'
        finalize_workbook(wb)
        wb.save(response)

        return response

    def _group_allotments(self, queryset, include_transfer_status=False):
        """Group allotments by company → item name → port code (case-insensitive for item name)"""
        grouped_data = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

        for allotment in queryset:
            company_name = allotment.company.name if allotment.company else "Unknown"
            port_code = allotment.port.code if allotment.port else "Unknown Port"
            # Use uppercase for grouping key to make it case-insensitive, but keep original for display
            item_name = allotment.item_name or "Unknown"
            item_name_key = item_name.upper()  # Case-insensitive grouping key

            allot_data = {
                'date': format_date(allotment.created_on) if allotment.created_on else '--',
                'port': port_code,
                'quantity': _decimal_or_default(allotment.required_quantity),
                'unit_price': _decimal_or_default(allotment.unit_value_per_unit),
                'value': _decimal_or_default(allotment.required_value),
                'exchange_rate': _decimal_or_default(allotment.exchange_rate, DEFAULT_EXCHANGE_RATE),
                'invoice': allotment.invoice or '--',
                'eta': allotment.estimated_arrival_date.strftime(
                    '%d-%m-%Y') if allotment.estimated_arrival_date else '--',
                'is_boe': allotment.is_boe,
                'is_approved': allotment.is_approved,
                'details': []
            }

            # Add allotment details
            for detail in allotment.allotment_details.all():
                license_obj = detail.item.license if detail.item else None
                allot_data['details'].append({
                    'dfia_no': license_obj.license_number if license_obj else '--',
                    'exporter_name': (license_obj.exporter.name if license_obj and license_obj.exporter else '--'),
                    'dfia_date': license_obj.license_date.strftime(
                        '%d-%m-%Y') if license_obj and license_obj.license_date else '--',
                    'dfia_port': license_obj.port.code if license_obj and license_obj.port else '--',
                    'item_sr_no': str(detail.item.serial_number) if detail.item else '--',
                    'dfia_qty': _decimal_or_default(detail.qty),
                    'dfia_value': _decimal_or_default(detail.cif_fc),
                })
                if include_transfer_status:
                    history = getattr(license_obj, 'allotment_transfer_history', ())
                    ownership = getattr(license_obj, 'ownership', None)
                    allot_data['details'][-1]['transfer_status'] = format_transfer_status(
                        latest_transfer(history), lookup_state=getattr(ownership, 'dgft_transfer_lookup', ''),
                        has_history=bool(history),
                    )

            # Store original item_name for display
            allot_data['item_name'] = item_name
            grouped_data[company_name][item_name_key][port_code].append(allot_data)

        return grouped_data

    # Add methods to the viewset class
    viewset_class.download_grouped_export = download_grouped_export
    viewset_class._export_grouped_pdf = _export_grouped_pdf
    viewset_class._export_grouped_xlsx = _export_grouped_xlsx
    viewset_class._group_allotments = _group_allotments

    return viewset_class
