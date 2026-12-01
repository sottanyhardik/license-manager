from django.db import transaction
from rest_framework import serializers

from .models import MASTER_REGISTRY, ItemName, MasterChange

# model -> its natural-key field, from the registry (drives FK-by-natural-key).
_NATURAL_KEY_BY_MODEL = {model: nk for model, nk, _ in MASTER_REGISTRY}


def _fk_natural_key_fields(model):
    """For each ForeignKey on ``model`` whose TARGET is itself a registered
    master, build a ``SlugRelatedField`` that reads/writes the parent by its
    NATURAL KEY instead of its raw integer id.

    Why: ids diverge across servers (ADR-001 Decision 2), so a mirror consumer
    must resolve FKs by the parent's stable business key, never by id. Emitting
    FKs as natural keys makes the payload portable and lets the consumer sync
    resolve them locally. Nullable FKs stay ``allow_null``.
    """
    extra = {}
    for field in model._meta.get_fields():
        if not (field.is_relation and field.many_to_one and field.concrete):
            continue
        parent = field.related_model
        parent_nk = _NATURAL_KEY_BY_MODEL.get(parent)
        if not parent_nk:
            continue  # target isn't a registered master — leave as default
        extra[field.name] = serializers.SlugRelatedField(
            slug_field=parent_nk,
            queryset=parent.objects.all(),
            required=not field.null,
            allow_null=field.null,
        )
    return extra


class ItemNameSerializerBase(serializers.ModelSerializer):
    @staticmethod
    def _validate_parent(item, attrs):
        parent = attrs.get("parent", item.parent if item and item.parent_id else None)
        if item and item.parent_id and (parent is None or parent.pk != item.parent_id):
            raise serializers.ValidationError({"parent": "An existing sub-item must keep its parent."})
        if parent is None:
            return
        if item and (item.pk == parent.pk or item.sub_items.exists()):
            raise serializers.ValidationError({"parent": "A parent Item Name cannot be made a sub-item."})
        if parent.parent_id:
            raise serializers.ValidationError({"parent": "Select a top-level Item Name."})
        if not parent.is_active and (item is None or item.parent_id != parent.pk):
            raise serializers.ValidationError({"parent": "Select an active Item Name."})
        name = attrs.get("name", item.name if item else "")
        siblings = parent.sub_items.all()
        if item:
            siblings = siblings.exclude(pk=item.pk)
        key = " ".join(name.split()).upper()
        if any(" ".join(sibling.split()).upper() == key for sibling in siblings.values_list("name", flat=True)):
            raise serializers.ValidationError({"name": "This parent already has a sub-item with this name."})

    @staticmethod
    def _lock_items(item_ids):
        items = {item.pk: item for item in ItemName.objects.select_for_update().filter(pk__in=item_ids).order_by("pk")}
        if len(items) != len(set(item_ids)):
            raise serializers.ValidationError({"parent": "The selected Item Name no longer exists."})
        return items

    @transaction.atomic
    def create(self, validated_data):
        parent = validated_data.get("parent")
        if parent:
            validated_data["parent"] = self._lock_items([parent.pk])[parent.pk]
            self._validate_parent(None, validated_data)
        return super().create(validated_data)

    @transaction.atomic
    def update(self, instance, validated_data):
        parent = validated_data.get("parent")
        item_ids = [instance.pk]
        if parent:
            item_ids.append(parent.pk)
        if instance.parent_id:
            item_ids.append(instance.parent_id)
        locked = self._lock_items(item_ids)
        instance = locked[instance.pk]
        if parent:
            validated_data["parent"] = locked[parent.pk]
        self._validate_parent(instance, validated_data)
        return super().update(instance, validated_data)


def _make_serializer(model):
    meta = type("Meta", (), {"model": model, "fields": "__all__"})
    attrs = {"Meta": meta, **_fk_natural_key_fields(model)}
    # Keyless masters key on `uid`, which is model-level editable=False (so the
    # ORM never lets a user edit it). But the DETERMINISTIC uid MUST be written
    # through the API verbatim (it is the natural key that drives convergence —
    # ADR-001 Decision 6), so expose it as a writable serializer field for the
    # models that use it as their natural key. Not required on update.
    if _NATURAL_KEY_BY_MODEL.get(model) == "uid":
        attrs["uid"] = serializers.UUIDField(required=False)
    base = ItemNameSerializerBase if model is ItemName else serializers.ModelSerializer
    return type(f"{model.__name__}Serializer", (base,), attrs)


# One ModelSerializer per master, generated from the registry.
SERIALIZERS = {model: _make_serializer(model) for model, _, _ in MASTER_REGISTRY}


class MasterChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = MasterChange
        fields = ["id", "model_label", "natural_key", "op", "at"]
