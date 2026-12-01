from django.conf import settings
from django.db import models


class NormImportApproval(models.Model):
    """An exact source identity approved for one SION."""
    norm = models.ForeignKey("core.SionNormClassModel", on_delete=models.PROTECT)
    norm_parent = models.ForeignKey("core.ItemNameNormMembership", on_delete=models.PROTECT)
    description_hash = models.CharField(max_length=64)
    description = models.TextField()
    hsn = models.CharField(max_length=20)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    approved_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["norm", "description_hash", "hsn"], name="unique_norm_exact_import_approval"),
        ]
