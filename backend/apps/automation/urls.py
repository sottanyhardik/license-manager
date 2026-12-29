from django.urls import path

from apps.automation.api.views import AutomationDashboardView, PipelineReportCsvView

app_name = "automation"
urlpatterns = [
    path("dashboard/", AutomationDashboardView.as_view(), name="dashboard"),
    path("pipeline-report/", PipelineReportCsvView.as_view(), name="pipeline-report"),
]
