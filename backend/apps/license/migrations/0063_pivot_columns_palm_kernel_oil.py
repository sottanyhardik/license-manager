from django.db import migrations

E126_ORDER = ["YEAST", "FOOD FLAVOUR", "PALM KERNEL OIL", "OLIVE OIL"]


def forwards(apps, schema_editor):
    """E126 column order starts YEAST, FOOD FLAVOUR, PALM KERNEL OIL, OLIVE OIL (then the rest);
    the pivot shows category PKO as PALM KERNEL OIL, so E126/E132 orders use that name."""
    Columns = apps.get_model("license", "PivotNormColumns")
    for row in Columns.objects.filter(norm_scope__in=["E126", "E132"]):
        cats = ["PALM KERNEL OIL" if c == "PKO" else c for c in row.categories]
        if row.norm_scope == "E126":
            cats = E126_ORDER + [c for c in cats if c not in E126_ORDER]
        if cats != row.categories:
            row.categories = cats
            row.save(update_fields=["categories"])


class Migration(migrations.Migration):
    dependencies = [("license", "0062_sion_rule_allow_excess_reallocation")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
