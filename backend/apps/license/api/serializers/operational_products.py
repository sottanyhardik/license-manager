"""Batch the approved Item Names presented by operational document serializers."""
from django.db.models import prefetch_related_objects
from rest_framework import serializers

from apps.license.services.product_intelligence.operational_confirmation import approved_names_by_source


class OperationalProductListSerializer(serializers.ListSerializer):
    def to_representation(self, data):
        documents = list(data.all() if hasattr(data, "all") else data)
        self.child.prepare_approved_products(documents)
        return super().to_representation(documents)


class OperationalProductRowMixin:
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if "approved_products_by_source" not in self.context:
            data.pop("approved_item_names", None)
        return data


class OperationalProductDocumentMixin:
    include_approved_products_on_list = True

    def prepare_approved_products(self, documents):
        request = self.context.get("request")
        if request is not None and request.method not in {"GET", "HEAD"}:
            return
        action = getattr(self.context.get("view"), "action", None)
        if action == "list" and not self.include_approved_products_on_list:
            return
        prefetch_related_objects(documents, f"{self.product_lines}__{self.product_source}__hs_code")
        sources = {
            source.pk: source
            for document in documents
            for line in getattr(document, self.product_lines).all()
            if (source := getattr(line, self.product_source)) is not None
        }
        self.context["approved_products_by_source"] = approved_names_by_source(sources.values())

    def to_representation(self, instance):
        if not isinstance(self.parent, OperationalProductListSerializer):
            self.prepare_approved_products([instance])
        return super().to_representation(instance)
