from django.conf import settings
from django.db import models


class ProductIdentificationConfirmation(models.Model):
    """Append-only decision for a particular source revision and approval version."""

    BOE = "boe"
    ALLOTMENT = "allotment"
    KINDS = ((BOE, "BOE"), (ALLOTMENT, "Allotment"))

    kind = models.CharField(max_length=9, choices=KINDS)
    # Snapshot identifiers preserve the audit trail through ordinary operation deletion.
    row_id = models.PositiveBigIntegerField()
    document_id = models.PositiveBigIntegerField()
    import_item_id = models.PositiveBigIntegerField()
    source_revision = models.PositiveIntegerField()
    approval = models.ForeignKey(
        "license.ImportItemMappingApproval", on_delete=models.PROTECT, related_name="+", null=True, blank=True,
    )
    planning_item = models.ForeignKey(
        "core.ItemNameModel", on_delete=models.PROTECT, related_name="+", null=True, blank=True,
    )
    approval_version = models.PositiveIntegerField()
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    confirmed_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(
                fields=("kind", "row_id", "-id"),
                condition=models.Q(planning_item__isnull=False),
                name="product_planning_latest",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(planning_item__isnull=True, approval__isnull=False)
                    | models.Q(planning_item__isnull=False, approval__isnull=True)
                ),
                name="product_confirmation_decision",
            ),
            models.UniqueConstraint(
                fields=("kind", "row_id", "document_id", "import_item_id", "source_revision", "approval", "approval_version"),
                name="uniq_product_confirmation_revision",
            ),
        ]
