from django.urls import path

from apps.automation.api.views import AutomationDashboardView

app_name = "automation"
urlpatterns = [path("dashboard/", AutomationDashboardView.as_view(), name="dashboard")]
