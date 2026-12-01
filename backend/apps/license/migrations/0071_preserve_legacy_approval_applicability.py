"""Keep links already approved under the former normalized identity."""
import hashlib
import re
import unicodedata
from collections import defaultdict

import django.db.models.deletion
from django.db import migrations, models


def _legacy_hash(text):
    # Snapshot the normalization used by approvals before exact matching.
    text = unicodedata.normalize("NFKC", text).translate(str.maketrans({
        "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-",
        "‘": "'", "’": "'", "“": '"', "”": '"', "\u200b": None,
        "\u200c": None, "\u200d": None, "\ufeff": None,
    })).upper()
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,;)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r"(?<!\d)([,;])(?=[^\s\d])", r"\1 ", text).rstrip(" .,")
    return hashlib.sha256(text.encode()).hexdigest()


def preserve_legacy_links(apps, schema_editor):
    db = schema_editor.connection.alias
    approvals = apps.get_model("license", "ImportItemMappingApproval")
    versions = apps.get_model("license", "ImportItemMappingApprovalVersion")
    source = apps.get_model("license", "LicenseImportItemsModel")
    override = apps.get_model("license", "ImportItemNameOverride")
    legacy = {}
    for approval in approvals.objects.using(db).filter(is_active=True).prefetch_related("additional_items"):
        if hashlib.sha256(approval.description_key.encode()).hexdigest() != approval.key_hash:
            continue
        item_ids = {item.pk for item in approval.additional_items.all()}
        if approval.item_id:
            item_ids.add(approval.item_id)
        legacy[approval.key_hash, approval.hsn_code] = (approval, item_ids)
    if not legacy:
        return
    version_ids = {
        (approval_id, version): pk
        for approval_id, version, pk in versions.objects.using(db)
        .filter(approval_id__in=[approval.pk for approval, _ in legacy.values()])
        .order_by("pk").values_list("approval_id", "version", "pk")
    }
    excluded = set(override.objects.using(db).values_list("import_item_id", flat=True))
    hashes = {}
    candidates = {}
    originals = (source.objects.using(db).exclude(description__isnull=True).exclude(description="")
                 .order_by().values_list("pk", "description", "hs_code__hs_code"))
    for pk, description, hsn in originals.iterator(chunk_size=2000):
        if pk in excluded:
            continue
        if description not in hashes:
            hashes[description] = _legacy_hash(description)
        decision = legacy.get((hashes[description], (hsn or "").strip(" \t\n\r\u00a0")))
        if decision and decision[0].description != description:
            approval, expected = decision
            if version_id := version_ids.get((approval.pk, approval.version)):
                candidates[pk] = (version_id, expected)
    links = defaultdict(set)
    through = source.items.through
    for pk, item_id in (through.objects.using(db).filter(licenseimportitemsmodel_id__in=candidates)
                        .values_list("licenseimportitemsmodel_id", "itemnamemodel_id")):
        links[pk].add(item_id)
    source.objects.using(db).bulk_update([
        source(pk=pk, legacy_mapping_version_id=version_id)
        for pk, (version_id, expected) in candidates.items() if links[pk] == expected
    ], ["legacy_mapping_version"], batch_size=500)


class Migration(migrations.Migration):
    dependencies = [("license", "0070_product_identification_confirmation")]

    operations = [
        migrations.AddField(
            model_name="licenseimportitemsmodel",
            name="legacy_mapping_version",
            field=models.ForeignKey(to="license.importitemmappingapprovalversion", null=True, blank=True,
                                    editable=False, on_delete=django.db.models.deletion.PROTECT, related_name="+"),
        ),
        migrations.RunPython(preserve_legacy_links, migrations.RunPython.noop),
    ]
