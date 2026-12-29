"""Read-only Automation Dashboard API (P5a)."""
from django.db.models import Count, Max, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import ReportPermission
from apps.automation.models import AutomationJob as J
from apps.automation.services import reports

LIST_LIMIT = 20


class AutomationDashboardView(APIView):
    permission_classes = [ReportPermission]

    def get(self, request):
        counts = dict(J.objects.values_list("status").annotate(n=Count("id")))
        totals = {status: counts.get(status, 0) for status, _ in J.STATUS_CHOICES}
        by_type = [
            {"job_type": r["job_type"], "total": r["total"], **{s.lower(): r[s.lower()] for s in (J.PENDING, J.RUNNING, J.NEEDS_HUMAN, J.FAILED, J.DEAD, J.SUCCEEDED)},
             "last_success_at": r["last_success_at"]}
            for r in J.objects.values("job_type").annotate(
                total=Count("id"), last_success_at=Max("finished_at", filter=Q(status=J.SUCCEEDED)),
                **{s.lower(): Count("id", filter=Q(status=s)) for s in (J.PENDING, J.RUNNING, J.NEEDS_HUMAN, J.FAILED, J.DEAD, J.SUCCEEDED)},
            ).order_by("job_type")
        ]
        needs_human = list(J.objects.filter(status=J.NEEDS_HUMAN).order_by("updated_on").values_list("id", "job_type", "key", "human_reason", "human_prompt", "updated_on")[:LIST_LIMIT])
        failures = list(J.objects.filter(status__in=[J.FAILED, J.DEAD]).order_by("-updated_on").values(
            "id", "job_type", "key", "status", "attempts", "max_attempts", "last_error", "updated_on")[:LIST_LIMIT])
        return Response({
            "generated_at": timezone.now(),
            "totals": totals,
            "by_type": by_type,
            "needs_human": [dict(zip(("id", "job_type", "key", "reason", "prompt", "waiting_since"), row)) for row in needs_human],
            "recent_failures": failures,
            "last_success_at": J.objects.filter(status=J.SUCCEEDED).aggregate(m=Max("finished_at"))["m"],
            "pipeline": reports.pipeline_summary(),
        })


class PipelineReportCsvView(APIView):
    permission_classes = [ReportPermission]

    def get(self, request):
        response = HttpResponse(reports.exceptions_csv(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="licence-pipeline-exceptions.csv"'
        return response
