from rest_framework import serializers

from apps.license.services.sion.plan_views import GROUPS


class PlanViewsQuerySerializer(serializers.Serializer):
    group_by = serializers.ChoiceField(choices=GROUPS, required=False)
    norm = serializers.CharField(required=False, allow_blank=True)
    license_number = serializers.CharField(required=False, allow_blank=True)
    rule_id = serializers.IntegerField(required=False, min_value=1)
    item_name = serializers.CharField(required=False, allow_blank=True)
    hs_code = serializers.CharField(required=False, allow_blank=True)
    # Only PLANNED exists until an approval stage is decided (OD-1).
    stage = serializers.ChoiceField(choices=["PLANNED"], required=False, default="PLANNED")

    def validate_norm(self, v):
        return v.strip().upper()
