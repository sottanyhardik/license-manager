from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from apps.license.models import (
    AllocationPriceBand,
    AllocationTarget,
    ImportItemGroup,
    ImportItemGroupMember,
    LicenceAllocationConfiguration,
    LicenseExportItemModel,
    LicenseImportItemsModel,
)


def validate_model(instance):
    try:
        instance.full_clean()
    except DjangoValidationError as exc:
        raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc


def _valid_id(value):
    return type(value) is int and value > 0


def _scoped_group(configuration, group_id):
    today = timezone.localdate()
    return ImportItemGroup.objects.filter(
        pk=group_id, license_id=configuration.license_id, is_active=True,
    ).filter(
        Q(sion_id=configuration.sion_id) | Q(sion__isnull=True),
        Q(effective_from__isnull=True) | Q(effective_from__lte=today),
        Q(effective_to__isnull=True) | Q(effective_to__gte=today),
    ).first()


def configuration_sources(configuration):
    data = configuration.config
    if not isinstance(data, dict):
        raise serializers.ValidationError({"config": "Configuration must be an object."})
    group_id = data.get("source_group_id")
    if configuration.status == LicenceAllocationConfiguration.STATUS_PUBLISHED and "published_source_import_item_ids" in data:
        return data["published_source_import_item_ids"], group_id
    ids = data.get("source_import_item_ids", [])
    if not isinstance(ids, list) or any(not _valid_id(value) for value in ids) or len(ids) != len(set(ids)):
        raise serializers.ValidationError({"config": "Select distinct source import items."})
    if group_id is not None:
        group = _scoped_group(configuration, group_id) if _valid_id(group_id) else None
        if ids or not group:
            raise serializers.ValidationError({"config": "Select an active group in this licence and norm, or select individual sources."})
        ids = list(group.members.filter(is_active=True).values_list("import_item_id", flat=True))
        if not ids:
            raise serializers.ValidationError({"config": "The selected source group has no active members."})
    if ids:
        sources = LicenseImportItemsModel.objects.filter(license_id=configuration.license_id, pk__in=ids)
        if sources.count() != len(ids):
            raise serializers.ValidationError({"config": "Each source import item must belong to the configuration licence."})
        if configuration.sion_id and sources.filter(confirmed_norm_parent__isnull=False).exclude(
            confirmed_norm_parent__norm_id=configuration.sion_id,
        ).exists():
            raise serializers.ValidationError({"config": "A selected source is confirmed for a different SION norm."})
    return ids, group_id


def _validate_supported_configuration(configuration):
    from apps.license.services.universal_allocation_engine import (
        SUPPORTED_ALLOCATION_METHODS,
        SUPPORTED_SHORTFALL_BEHAVIOURS,
    )

    if configuration.allocation_method not in SUPPORTED_ALLOCATION_METHODS:
        raise serializers.ValidationError({"allocation_method": "This allocation method is unavailable."})
    if configuration.shortfall_behaviour not in SUPPORTED_SHORTFALL_BEHAVIOURS:
        raise serializers.ValidationError({"shortfall_behaviour": "This shortfall behaviour is unavailable."})


def _validate_targets(configuration, targets, *, publishing=False):
    active_targets = [row for row in targets if row.is_active]
    if publishing and not active_targets:
        raise serializers.ValidationError({"targets": "Select an active target before publishing."})
    if sum((row.percentage or Decimal("0") for row in active_targets), Decimal("0")) > Decimal("100"):
        raise serializers.ValidationError({"targets": "Active target percentages cannot exceed 100%."})
    target_ids = set()
    for row in active_targets:
        target = row.target_item
        if not target or not target.is_active or target.pk in target_ids:
            raise serializers.ValidationError({"targets": "Each active target needs a distinct active reporting Item Name."})
        target_ids.add(target.pk)
        if row.target_group_id and not _scoped_group(configuration, row.target_group_id):
            raise serializers.ValidationError({"targets": "Target groups must be active in the selected licence and norm."})
        if not isinstance(row.config, dict):
            raise serializers.ValidationError({"targets": "Target configuration must be an object."})
        import_id = row.config.get("target_import_item_id")
        export_id = row.config.get("target_export_item_id")
        if import_id is not None and export_id is not None:
            raise serializers.ValidationError({"targets": "Use either an import row or an export row for a target."})
        if import_id is not None and (
            not _valid_id(import_id) or not LicenseImportItemsModel.objects.filter(
                pk=import_id, license_id=configuration.license_id, items=target,
            ).exists()
        ):
            raise serializers.ValidationError({"targets": "The import target must have the selected Item Name on this licence."})
        if export_id is not None and (
            not _valid_id(export_id) or not LicenseExportItemModel.objects.filter(
                pk=export_id, license_id=configuration.license_id, norm_class_id=configuration.sion_id, item=target,
            ).exists()
        ):
            raise serializers.ValidationError({"targets": "The export target must match the selected licence, norm and Item Name."})
        if import_id is None and export_id is None and configuration.sion_id:
            scoped_norms = target.norms.all()
            if scoped_norms.exists() and not scoped_norms.filter(pk=configuration.sion_id).exists():
                raise serializers.ValidationError({"targets": "The reporting target is mapped to a different norm."})


class ImportItemGroupMemberSerializer(serializers.ModelSerializer):
    import_item_description = serializers.CharField(source="import_item.description", read_only=True)
    import_item_serial_number = serializers.IntegerField(source="import_item.serial_number", read_only=True)

    class Meta:
        model = ImportItemGroupMember
        fields = (
            "id",
            "import_item",
            "import_item_description",
            "import_item_serial_number",
            "priority",
            "manual_quantity",
            "manual_percentage",
            "is_active",
        )


class ImportItemGroupSerializer(serializers.ModelSerializer):
    members = ImportItemGroupMemberSerializer(many=True, required=False)

    class Meta:
        model = ImportItemGroup
        fields = (
            "id",
            "license",
            "sion",
            "name",
            "description",
            "distribution_method",
            "priority",
            "allocation_percentage",
            "rate",
            "max_rate",
            "quantity_capacity",
            "cif_capacity",
            "effective_from",
            "effective_to",
            "is_active",
            "config",
            "members",
            "created_on",
            "modified_on",
        )
        read_only_fields = ("id", "created_on", "modified_on")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        candidate = self.instance or ImportItemGroup()
        for key, value in attrs.items():
            if key != "members":
                setattr(candidate, key, value)
        validate_model(candidate)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        members = validated_data.pop("members", [])
        group = ImportItemGroup.objects.create(**validated_data)
        self._replace_members(group, members)
        return group

    @transaction.atomic
    def update(self, instance, validated_data):
        members = validated_data.pop("members", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        validate_model(instance)
        instance.save()
        if members is not None:
            self._replace_members(instance, members)
        return instance

    def _replace_members(self, group, members):
        group.members.all().update(is_active=False)
        for member in members:
            row = ImportItemGroupMember(group=group, **member)
            validate_model(row)
            row.save()


class AllocationTargetSerializer(serializers.ModelSerializer):
    target_item_name = serializers.CharField(source="target_item.name", read_only=True)
    target_group_name = serializers.CharField(source="target_group.name", read_only=True)

    class Meta:
        model = AllocationTarget
        fields = (
            "id",
            "target_item",
            "target_item_name",
            "target_group",
            "target_group_name",
            "name",
            "priority",
            "percentage",
            "unit_price",
            "min_rate",
            "max_rate",
            "quantity_capacity",
            "cif_capacity",
            "is_active",
            "config",
        )


class AllocationPriceBandSerializer(serializers.ModelSerializer):
    class Meta:
        model = AllocationPriceBand
        fields = (
            "id",
            "name",
            "priority",
            "minimum",
            "maximum",
            "include_minimum",
            "include_maximum",
            "target_rate",
            "max_rate",
            "config",
        )


class LicenceAllocationConfigurationSerializer(serializers.ModelSerializer):
    targets = AllocationTargetSerializer(many=True, required=False)
    price_bands = AllocationPriceBandSerializer(many=True, required=False)
    license_number = serializers.CharField(source="license.license_number", read_only=True)
    sion_code = serializers.CharField(source="sion.norm_class", read_only=True)
    published_by_username = serializers.CharField(source="published_by.username", read_only=True)

    class Meta:
        model = LicenceAllocationConfiguration
        fields = (
            "id",
            "uid",
            "license",
            "license_number",
            "sion",
            "sion_code",
            "name",
            "description",
            "status",
            "version",
            "published_at",
            "published_by",
            "published_by_username",
            "allocation_method",
            "percentage_basis",
            "shortfall_behaviour",
            "config",
            "targets",
            "price_bands",
            "created_on",
            "modified_on",
        )
        read_only_fields = ("id", "uid", "version", "published_at", "published_by", "created_on", "modified_on")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance and self.instance.status != LicenceAllocationConfiguration.STATUS_DRAFT:
            raise serializers.ValidationError("Only draft configurations can be edited.")
        if attrs.get("status", LicenceAllocationConfiguration.STATUS_DRAFT) != LicenceAllocationConfiguration.STATUS_DRAFT:
            raise serializers.ValidationError("Use the publish action to publish a draft.")
        candidate = LicenceAllocationConfiguration()
        if self.instance:
            candidate = LicenceAllocationConfiguration.objects.get(pk=self.instance.pk)
        for key, value in attrs.items():
            if key not in {"targets", "price_bands"}:
                setattr(candidate, key, value)
        validate_model(candidate)
        _validate_supported_configuration(candidate)
        configuration_sources(candidate)
        data = attrs.get("targets")
        targets = (
            [AllocationTarget(**values) for values in data]
            if data is not None else candidate.targets.all() if candidate.pk else []
        )
        _validate_targets(candidate, targets)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        targets = validated_data.pop("targets", [])
        price_bands = validated_data.pop("price_bands", [])
        configuration = LicenceAllocationConfiguration.objects.create(**validated_data)
        self._replace_children(configuration, targets, price_bands)
        return configuration

    @transaction.atomic
    def update(self, instance, validated_data):
        instance = LicenceAllocationConfiguration.objects.select_for_update().get(pk=instance.pk)
        if instance.status != LicenceAllocationConfiguration.STATUS_DRAFT:
            raise serializers.ValidationError("Only draft configurations can be edited.")
        targets = validated_data.pop("targets", None)
        price_bands = validated_data.pop("price_bands", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        validate_model(instance)
        instance.save()
        self._replace_children(instance, targets, price_bands)
        return instance

    @transaction.atomic
    def publish(self, user):
        instance = self.instance
        if instance is None:
            raise serializers.ValidationError("Configuration is required.")
        instance = LicenceAllocationConfiguration.objects.select_for_update().get(pk=instance.pk)
        if instance.status == LicenceAllocationConfiguration.STATUS_PUBLISHED:
            return instance
        if instance.status != LicenceAllocationConfiguration.STATUS_DRAFT:
            raise serializers.ValidationError("Only draft configurations can be published.")
        _validate_supported_configuration(instance)
        source_ids, _group_id = configuration_sources(instance)
        instance.config = {**instance.config, "published_source_import_item_ids": source_ids}
        _validate_targets(instance, list(instance.targets.all()), publishing=True)
        instance.status = LicenceAllocationConfiguration.STATUS_PUBLISHED
        instance.published_at = timezone.now()
        instance.published_by = user if getattr(user, "is_authenticated", False) else None
        validate_model(instance)
        instance.save()
        return instance

    def _replace_children(self, configuration, targets, price_bands):
        if targets is not None:
            configuration.targets.all().delete()
            for target in targets:
                row = AllocationTarget(configuration=configuration, **target)
                validate_model(row)
                row.save()
        if price_bands is not None:
            configuration.price_bands.all().delete()
            for price_band in price_bands:
                row = AllocationPriceBand(configuration=configuration, **price_band)
                validate_model(row)
                row.save()
