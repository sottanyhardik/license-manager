"""Registry + audit tables for the DFIA PDF pipeline.

Licences themselves are NOT stored here: an approved document is imported into
the existing ``license.LicenseDetailsModel`` / ``LicenseImportItemsModel``.
"""
from django.conf import settings
from django.db import models


class Status(models.TextChoices):
    DISCOVERED = "DISCOVERED"
    QUEUED = "QUEUED"
    EXTRACTING = "EXTRACTING"
    CLASSIFYING = "CLASSIFYING"
    PARSING = "PARSING"
    VALIDATING = "VALIDATING"
    COMPLETED = "COMPLETED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    FAILED = "FAILED"
    DUPLICATE = "DUPLICATE"
    NON_DFIA = "NON_DFIA"
    REJECTED = "REJECTED"
    IMPORTED = "IMPORTED"


class Classification(models.TextChoices):
    DFIA_TRANSFERABLE = "DFIA_TRANSFERABLE"
    DFIA_NON_TRANSFERABLE = "DFIA_NON_TRANSFERABLE"
    DFIA_INVALID = "DFIA_INVALID"
    NON_DFIA = "NON_DFIA"
    UNKNOWN = "UNKNOWN"


class ParserDocument(models.Model):
    sha256 = models.CharField(max_length=64, db_index=True)
    path = models.CharField(max_length=1000, unique=True)  # absolute; file is never modified
    original_filename = models.CharField(max_length=500)
    relative_dir = models.CharField(max_length=1000, blank=True, default="")
    size_bytes = models.BigIntegerField(default=0)
    duplicate_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="duplicates")

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DISCOVERED, db_index=True)
    status_detail = models.TextField(blank=True, default="")
    page_count = models.PositiveIntegerField(default=0)

    classification = models.CharField(max_length=24, choices=Classification.choices, blank=True, default="")
    classification_confidence = models.FloatField(null=True, blank=True)
    classification_evidence = models.JSONField(default=dict, blank=True)  # {reasons: [...], pages: [...]}

    licence_number = models.CharField(max_length=50, blank=True, default="", db_index=True)
    exporter_name = models.CharField(max_length=300, blank=True, default="")
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    parsed_data = models.JSONField(default=dict, blank=True)  # every value as read; null = not found
    field_sources = models.JSONField(default=dict, blank=True)  # field -> page number
    validation_issues = models.JSONField(default=list, blank=True)
    extraction_confidence = models.FloatField(null=True, blank=True)

    parser_version = models.CharField(max_length=20, blank=True, default="")
    attempts = models.PositiveIntegerField(default=0)
    locked_at = models.DateTimeField(null=True, blank=True)  # processing lock; stale after timeout
    lock_token = models.CharField(max_length=40, blank=True, default="")

    licence = models.ForeignKey("license.LicenseDetailsModel", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="parser_documents")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    discovered_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["relative_dir", "original_filename"]

    def __str__(self):
        return f"{self.original_filename} [{self.status}]"


class ParserPage(models.Model):
    class Kind(models.TextChoices):
        TEXT = "TEXT"
        SCANNED = "SCANNED"
        MIXED = "MIXED"
        BLANK = "BLANK"

    document = models.ForeignKey(ParserDocument, on_delete=models.CASCADE, related_name="pages")
    number = models.PositiveIntegerField()  # 1-based
    kind = models.CharField(max_length=8, choices=Kind.choices)
    engine = models.CharField(max_length=20)  # pymupdf | pypdf | tesseract
    text = models.TextField(blank=True, default="")  # original extracted text, unmodified
    ocr_confidence = models.FloatField(null=True, blank=True)
    has_tables = models.BooleanField(default=False)
    tables = models.JSONField(default=list, blank=True)

    class Meta:
        unique_together = [("document", "number")]
        ordering = ["number"]


class ParserImportItem(models.Model):
    document = models.ForeignKey(ParserDocument, on_delete=models.CASCADE, related_name="items")
    serial_number = models.CharField(max_length=20, blank=True, default="")
    description = models.TextField(blank=True, default="")
    hs_code = models.CharField(max_length=20, blank=True, default="")
    quantity = models.CharField(max_length=40, blank=True, default="")  # as printed; no coercion
    unit = models.CharField(max_length=20, blank=True, default="")
    value = models.CharField(max_length=40, blank=True, default="")
    sion = models.CharField(max_length=20, blank=True, default="")
    conditions = models.TextField(blank=True, default="")
    source_page = models.PositiveIntegerField(null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["id"]


class ParserLog(models.Model):
    document = models.ForeignKey(ParserDocument, on_delete=models.CASCADE, related_name="logs")
    at = models.DateTimeField(auto_now_add=True)
    stage = models.CharField(max_length=20)
    level = models.CharField(max_length=8, default="INFO")
    message = models.TextField()
    actor = models.CharField(max_length=150, blank=True, default="")

    class Meta:
        ordering = ["at", "id"]
