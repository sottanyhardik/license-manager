"""E132 Rule 80 Group 1 (owner approval): CHEESE is the shared pool, with CREAM, BUTTER, SUNFLOWER OIL and CANOLA OIL as its children.

Items are reusable masters with no norm hard-coded; the E132 association lives only in the norm-parent/child
memberships. Idempotent (get_or_create) and reversible (removes only the E132 memberships of these four products).
"""
from django.db import migrations

PARENT = "CHEESE"
NORM = "E132"
CHILDREN = ("CREAM", "BUTTER", "SUNFLOWER OIL", "CANOLA OIL", "RAPESEED OIL")


def forwards(apps, schema_editor):
    Item = apps.get_model("core", "ItemNameModel")
    Norm = apps.get_model("core", "SionNormClassModel")
    Parent = apps.get_model("core", "ItemNameNormMembership")
    Child = apps.get_model("core", "ItemNameChildMembership")
    for name in CHILDREN:
        if not Item.objects.filter(name__iexact=name).exists():
            Item.objects.create(name=name, normalized_name=name, is_active=True)
    norm = Norm.objects.filter(norm_class=NORM).first()
    parent = Item.objects.filter(name__iexact=PARENT, parent__isnull=True).first()
    if norm is None or parent is None:
        return  # fresh database without the E132 norm or CHEESE master: nothing to associate yet
    membership, _ = Parent.objects.get_or_create(norm=norm, parent=parent, defaults={"is_active": True})
    if not membership.is_active:
        membership.is_active = True
        membership.save(update_fields=["is_active"])
    for name in CHILDREN:
        product = Item.objects.filter(name__iexact=name).first()
        child, _ = Child.objects.get_or_create(norm_parent=membership, product=product, defaults={"is_active": True})
        if not child.is_active:
            child.is_active = True
            child.save(update_fields=["is_active"])


def backwards(apps, schema_editor):
    Child = apps.get_model("core", "ItemNameChildMembership")
    Child.objects.filter(
        norm_parent__norm__norm_class=NORM, norm_parent__parent__name__iexact=PARENT, product__name__in=CHILDREN,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0022_item_name_norm_memberships")]
    operations = [migrations.RunPython(forwards, backwards)]
