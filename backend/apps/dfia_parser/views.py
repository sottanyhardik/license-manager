import io
import os

from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse
from openpyxl import Workbook
from rest_framework import status as http
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.accounts.permissions import LicensePermission

from . import tasks
from .models import ParserDocument, ParserImportItem, Status
from .serializers import (DocumentDetailSerializer, DocumentListSerializer, ItemSerializer, LogSerializer,
                          PageSerializer)
from .services import discovery, pipeline


class ParserDocumentViewSet(ReadOnlyModelViewSet):
    """All bulk work is queued to Celery; no request ever parses a PDF inline."""
    permission_classes = [LicensePermission]

    def get_queryset(self):
        qs = ParserDocument.objects.annotate(item_count=Count("items"))
        p = self.request.query_params
        if s := p.get("search"):
            qs = qs.filter(Q(original_filename__icontains=s) | Q(licence_number__icontains=s) | Q(exporter_name__icontains=s))
        for f in ("status", "classification"):
            if v := p.get(f):
                qs = qs.filter(**{f: v})
        return qs.order_by("relative_dir", "original_filename")

    def get_serializer_class(self):
        return DocumentDetailSerializer if self.action == "retrieve" else DocumentListSerializer

    @action(detail=False)
    def stats(self, request):
        c = dict(ParserDocument.objects.values_list("status").annotate(n=Count("id")))
        cl = dict(ParserDocument.objects.exclude(classification="").values_list("classification").annotate(n=Count("id")))
        return Response({
            "total": sum(c.values()), "by_status": c,
            "dfia_identified": sum(v for k, v in cl.items() if k.startswith("DFIA")),
            "parsed": c.get(Status.COMPLETED, 0) + c.get(Status.IMPORTED, 0),
            "failed": c.get(Status.FAILED, 0), "review_required": c.get(Status.REVIEW_REQUIRED, 0),
            "non_dfia": c.get(Status.NON_DFIA, 0), "duplicates": c.get(Status.DUPLICATE, 0),
            "import_items": ParserImportItem.objects.count(), "paused": pipeline.is_paused()})

    @action(detail=False, methods=["post"])
    def scan(self, request):
        stats = discovery.scan()
        return Response(stats)

    @action(detail=False, methods=["post"], url_path="process")
    def process(self, request):
        """body: {"ids": [..]} selected, {"all": true} everything unprocessed, {"failed": true} retry failures."""
        d = request.data
        qs = ParserDocument.objects.exclude(status=Status.DUPLICATE)
        if d.get("ids"):
            qs = qs.filter(pk__in=d["ids"])
        elif d.get("failed"):
            qs = qs.filter(status=Status.FAILED)
        elif d.get("all"):
            qs = qs.filter(status=Status.DISCOVERED)
        else:
            return Response({"detail": "ids, all or failed required"}, http.HTTP_400_BAD_REQUEST)
        ids = list(qs.values_list("id", flat=True))
        tasks.enqueue(ids)
        return Response({"queued": len(ids)}, http.HTTP_202_ACCEPTED)

    @action(detail=False, methods=["post"])
    def pause(self, request):
        pipeline.set_paused(True)
        return Response({"paused": True})

    @action(detail=False, methods=["post"])
    def resume(self, request):
        pipeline.set_paused(False)
        ids = list(ParserDocument.objects.filter(status=Status.QUEUED).values_list("id", flat=True))
        tasks.enqueue(ids)
        return Response({"paused": False, "requeued": len(ids)})

    @action(detail=True)
    def items(self, request, pk=None):
        return Response(ItemSerializer(self.get_object().items.all(), many=True).data)

    @action(detail=True)
    def logs(self, request, pk=None):
        return Response(LogSerializer(self.get_object().logs.all(), many=True).data)

    @action(detail=True)
    def pages(self, request, pk=None):
        return Response(PageSerializer(self.get_object().pages.all(), many=True).data)

    @action(detail=True)
    def pdf(self, request, pk=None):
        doc = self.get_object()
        if not os.path.isfile(doc.path):
            return Response({"detail": "file missing on disk"}, http.HTTP_404_NOT_FOUND)
        return FileResponse(open(doc.path, "rb"), content_type="application/pdf")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        try:
            lic = pipeline.approve_and_import(self.get_object(), request.user)
        except pipeline.ImportBlocked as exc:
            return Response({"detail": str(exc)}, http.HTTP_409_CONFLICT)
        return Response({"licence_id": lic.pk})

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        pipeline.reject(self.get_object(), request.user, request.data.get("reason", ""))
        return Response({"status": Status.REJECTED})

    @action(detail=False, url_path="export")
    def export(self, request):
        """?what=licences (default) | items — Excel."""
        wb, ws = Workbook(), None
        ws = wb.active
        if request.query_params.get("what") == "items":
            ws.append(["File", "Licence", "Serial", "Description", "HS code", "Quantity", "Unit", "Source page"])
            for i in ParserImportItem.objects.select_related("document"):
                ws.append([i.document.original_filename, i.document.licence_number, i.serial_number, i.description,
                           i.hs_code, i.quantity, i.unit, i.source_page])
        else:
            ws.append(["File", "Status", "Classification", "Confidence", "Licence", "Exporter", "Issued", "Expiry", "Items", "Issues"])
            for d in self.get_queryset():
                ws.append([d.original_filename, d.status, d.classification, d.classification_confidence, d.licence_number,
                           d.exporter_name, d.issue_date, d.expiry_date, d.item_count, len(d.validation_issues)])
        buf = io.BytesIO(); wb.save(buf)
        r = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        r["Content-Disposition"] = 'attachment; filename="dfia_parser_export.xlsx"'
        return r
