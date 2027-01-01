"""Read-only plan overview, mapping review and grouped plan views. Thin: parse -> service -> Response."""
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import LicenseReadOnlyPermission
from apps.license.models import LicenseDetailsModel
from apps.license.serializers.license_plan_overview import PlanViewsQuerySerializer
from apps.license.services.sion import import_item_dataset, licence_plan_overview, mapping_review, plan_views


class LicensePlanOverviewView(APIView):
    permission_classes = [LicenseReadOnlyPermission]

    def get(self, request, license_id):
        return Response(licence_plan_overview.build_overview(get_object_or_404(LicenseDetailsModel, pk=license_id)))


class LicenseMappingReviewView(APIView):
    permission_classes = [LicenseReadOnlyPermission]

    def get(self, request, license_id):
        return Response(mapping_review.mapping_review(get_object_or_404(LicenseDetailsModel, pk=license_id)))


class LicensePlanViewsView(APIView):
    permission_classes = [LicenseReadOnlyPermission]

    def get(self, request):
        s = PlanViewsQuerySerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        return Response(plan_views.plan_views(d.pop("group_by", None), d))


class LicenseImportItemDatasetView(APIView):
    permission_classes = [LicenseReadOnlyPermission]

    def get(self, request, license_id):
        return Response(import_item_dataset.build_dataset(get_object_or_404(LicenseDetailsModel, pk=license_id)))
