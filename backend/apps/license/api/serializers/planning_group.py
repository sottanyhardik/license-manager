from __future__ import annotations

from django.db import transaction
from rest_framework import serializers

from apps.license.models import PlanningGroup, PlanningGroupItem, PlanningGroupVersion


class PlanningGroupItemSerializer(serializers.ModelSerializer):
    canonical_item_name = serializers.CharField(source="canonical_item.name", read_only=True)

    class Meta:
        model = PlanningGroupItem
        fields = (
            "id",
            "canonical_item",
            "canonical_item_name",
            "priority",
            "split_percentage",
            "rate_mode",
            "rate",
            "min_rate",
            "max_rate",
            "is_active",
            "policy",
        )


class PlanningGroupVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanningGroupVersion
        fields = (
            "id",
            "version",
            "action",
            "previous_snapshot",
            "new_snapshot",
            "reason",
            "created_on",
            "created_by",
        )
        read_only_fields = fields


class PlanningGroupSerializer(serializers.ModelSerializer):
    items = PlanningGroupItemSerializer(many=True, required=False)
    change_reason = serializers.CharField(write_only=True, required=False, allow_blank=True, default="")

    class Meta:
        model = PlanningGroup
        fields = (
            "id",
            "name",
            "description",
            "planning_mode",
            "priority",
            "rate_mode",
            "split_percentage",
            "min_rate",
            "max_rate",
            "effective_from",
            "effective_to",
            "is_active",
            "owner_approved",
            "policy",
            "items",
            "change_reason",
            "created_on",
            "modified_on",
        )
        read_only_fields = ("id", "created_on", "modified_on")

    def validate_items(self, items):
        seen_ids = set()
        seen_normalized = set()
        for item in items:
            canonical_item = item.get("canonical_item")
            canonical_item_id = canonical_item.pk if canonical_item else None
            normalized_name = (getattr(canonical_item, "normalized_name", None) or getattr(canonical_item, "name", "")).strip().casefold()
            if canonical_item_id in seen_ids or normalized_name in seen_normalized:
                raise serializers.ValidationError("Duplicate canonical items are not allowed in one active planning group.")
            seen_ids.add(canonical_item_id)
            seen_normalized.add(normalized_name)
        return items

    def validate(self, attrs):
        attrs = super().validate(attrs)
        candidate = self.instance or PlanningGroup()
        for key, value in attrs.items():
            if key not in {"items", "change_reason"}:
                setattr(candidate, key, value)
        try:
            candidate.full_clean(exclude=["id"] if candidate.pk is None else None)
        except Exception as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", str(exc))) from exc
        return attrs


    def to_representation(self, instance):
        data = super().to_representation(instance)
        rows = instance.items.filter(is_active=True).select_related("canonical_item").order_by("priority", "canonical_item__name", "pk")
        data["items"] = PlanningGroupItemSerializer(rows, many=True).data
        return data

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items", [])
        reason = validated_data.pop("change_reason", "")
        group = PlanningGroup(**validated_data)
        group.full_clean()
        group.save()
        self._replace_items(group, items)
        self._create_version(group, PlanningGroupVersion.CREATE, {}, self._snapshot(group), reason)
        return group

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", None)
        reason = validated_data.pop("change_reason", "")
        previous_snapshot = self._snapshot(instance)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.full_clean()
        instance.save()
        if items is not None:
            self._replace_items(instance, items)
        instance.refresh_from_db()
        self._create_version(instance, PlanningGroupVersion.REVISE, previous_snapshot, self._snapshot(instance), reason)
        return instance

    def _replace_items(self, group, items):
        group.items.all().update(is_active=False)
        for item_data in items:
            membership = PlanningGroupItem(group=group, **item_data)
            membership.full_clean()
            membership.save()

    def _snapshot(self, group):
        rows = group.items.filter(is_active=True).select_related("canonical_item").order_by("priority", "canonical_item__name", "pk")
        return {
            "id": group.pk,
            "name": group.name,
            "description": group.description,
            "planning_mode": group.planning_mode,
            "priority": group.priority,
            "rate_mode": group.rate_mode,
            "split_percentage": str(group.split_percentage) if group.split_percentage is not None else None,
            "min_rate": str(group.min_rate) if group.min_rate is not None else None,
            "max_rate": str(group.max_rate) if group.max_rate is not None else None,
            "effective_from": group.effective_from.isoformat() if group.effective_from else None,
            "effective_to": group.effective_to.isoformat() if group.effective_to else None,
            "is_active": group.is_active,
            "owner_approved": group.owner_approved,
            "policy": group.policy,
            "items": [
                {
                    "id": row.pk,
                    "canonical_item": row.canonical_item_id,
                    "canonical_item_name": row.canonical_item.name,
                    "priority": row.priority,
                    "split_percentage": str(row.split_percentage) if row.split_percentage is not None else None,
                    "rate_mode": row.rate_mode,
                    "rate": str(row.rate) if row.rate is not None else None,
                    "min_rate": str(row.min_rate) if row.min_rate is not None else None,
                    "max_rate": str(row.max_rate) if row.max_rate is not None else None,
                    "is_active": row.is_active,
                    "policy": row.policy,
                }
                for row in rows
            ],
        }

    def _create_version(self, group, action, previous_snapshot, new_snapshot, reason):
        locked_group = PlanningGroup.objects.select_for_update().get(pk=group.pk)
        latest = locked_group.versions.order_by("-version").values_list("version", flat=True).first() or 0
        PlanningGroupVersion.objects.create(
            group=group,
            version=latest + 1,
            action=action,
            previous_snapshot=previous_snapshot,
            new_snapshot=new_snapshot,
            reason=reason,
        )
