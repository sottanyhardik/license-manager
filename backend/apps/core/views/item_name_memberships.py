from django.db import transaction
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.cache_utils import invalidate_item_pivot_on_commit
from apps.core.models import ItemNameChildMembership, ItemNameNormMembership
from apps.core.serializers import AuditSerializerMixin
from apps.core.views.master_view import MasterViewSet


class MembershipSerializer(AuditSerializerMixin):
    identity_fields = ()

    def validate(self, attrs):
        if self.instance:
            for field in self.identity_fields:
                if field in attrs and getattr(self.instance, f"{field}_id") != attrs[field].pk:
                    raise serializers.ValidationError({field: "Membership identity cannot be changed."})
        return super().validate(attrs)


class NormMembershipSerializer(MembershipSerializer):
    identity_fields = ("norm", "parent")
    norm_code = serializers.CharField(source="norm.norm_class", read_only=True)
    parent_name = serializers.CharField(source="parent.name", read_only=True)

    class Meta(MembershipSerializer.Meta):
        model = ItemNameNormMembership
        fields = "__all__"

    def validate(self, attrs):
        if not self.instance or attrs.get("is_active") is True:
            parent = attrs["parent"] if not self.instance else self.instance.parent
            if not parent.is_active or parent.is_tombstone:
                raise serializers.ValidationError({"parent": "Select an active Item Name."})
        elif self.instance.is_active and attrs.get("is_active") is False:
            raise serializers.ValidationError({"is_active": "Review dependent memberships before deactivating this norm parent."})
        return super().validate(attrs)


class ChildMembershipSerializer(MembershipSerializer):
    identity_fields = ("norm_parent", "product")
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta(MembershipSerializer.Meta):
        model = ItemNameChildMembership
        fields = "__all__"

    def validate(self, attrs):
        self._validate_availability(self.instance, attrs)
        return super().validate(attrs)

    @staticmethod
    def _validate_availability(instance, attrs):
        if instance and instance.is_active and attrs.get("is_active") is False:
            raise serializers.ValidationError({"is_active": "Review dependencies before retiring the membership."})
        if not instance or attrs.get("is_active") is True:
            product = instance.product if instance else attrs["product"]
            membership = instance.norm_parent if instance else attrs["norm_parent"]
            if product.pk == membership.parent_id:
                raise serializers.ValidationError({"product": "Select a different Item Name from the parent."})
            if not product.is_active or product.is_tombstone:
                raise serializers.ValidationError({"product": "Select an active Item Name."})
            if not membership.is_active:
                raise serializers.ValidationError({"norm_parent": "Select an active norm membership."})


class MembershipViewSet(MasterViewSet):
    @transaction.atomic
    def perform_create(self, serializer):
        super().perform_create(serializer)
        invalidate_item_pivot_on_commit()

    @transaction.atomic
    def perform_update(self, serializer):
        super().perform_update(serializer)
        invalidate_item_pivot_on_commit()


class ItemNameNormMembershipViewSet(MembershipViewSet):
    queryset = ItemNameNormMembership.objects.select_related("norm", "parent").order_by("pk")
    serializer_class = NormMembershipSerializer
    filterset_fields = ["norm", "parent", "is_active"]
    search_fields = ["norm__norm_class", "parent__name"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return _filter_memberships(super().get_queryset(), self.request.query_params, "norm", "parent")


class ItemNameChildMembershipViewSet(MembershipViewSet):
    queryset = ItemNameChildMembership.objects.select_related(
        "norm_parent", "norm_parent__norm", "norm_parent__parent", "product",
    ).order_by("pk")
    serializer_class = ChildMembershipSerializer
    filterset_fields = ["norm_parent", "product", "is_active"]
    search_fields = ["product__name", "norm_parent__parent__name"]

    def get_queryset(self):
        return _filter_memberships(super().get_queryset(), self.request.query_params, "norm_parent", "product")

    @action(detail=True, methods=["get"], url_path="retirement-preview")
    def retirement_preview(self, request, **kwargs):
        from apps.license.services.norm_membership_retirement import preview_retirement

        return Response(preview_retirement(self.get_object()))

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        from apps.license.services.norm_membership_retirement import retire_membership

        retire_membership(
            self.get_object().pk,
            choice=request.data.get("choice"), preview_token=request.data.get("preview_token"), user=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


def _filter_memberships(queryset, params, *identity_fields):
    for field in identity_fields:
        value = params.get(field)
        if value:
            if not value.isascii() or not value.isdecimal():
                raise serializers.ValidationError({field: "Use a numeric ID."})
            queryset = queryset.filter(**{f"{field}_id": value})
    active = params.get("is_active")
    if active in ("true", "false"):
        queryset = queryset.filter(is_active=active == "true")
    return queryset
