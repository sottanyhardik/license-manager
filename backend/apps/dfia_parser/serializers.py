from rest_framework import serializers

from .models import ParserDocument, ParserImportItem, ParserLog, ParserPage


class ItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParserImportItem
        exclude = ["document"]


class LogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParserLog
        exclude = ["document"]


class PageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParserPage
        exclude = ["document", "tables"]


class DocumentListSerializer(serializers.ModelSerializer):
    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = ParserDocument
        fields = ["id", "original_filename", "relative_dir", "status", "status_detail", "classification",
                  "classification_confidence", "licence_number", "exporter_name", "issue_date", "expiry_date",
                  "item_count", "extraction_confidence", "page_count", "attempts", "processed_at", "duplicate_of",
                  "licence"]


class DocumentDetailSerializer(DocumentListSerializer):
    class Meta(DocumentListSerializer.Meta):
        fields = DocumentListSerializer.Meta.fields + [
            "sha256", "classification_evidence", "parsed_data", "field_sources", "validation_issues", "parser_version"]
