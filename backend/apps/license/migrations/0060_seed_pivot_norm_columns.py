from django.db import migrations


def seed(apps, schema_editor):
    """Copy the code display sequences into the editable table, once."""
    from apps.license.services.pivot_rule_defaults import default_column_order

    Columns = apps.get_model("license", "PivotNormColumns")
    if Columns.objects.exists():
        return
    Columns.objects.bulk_create(
        Columns(norm_scope=norm, position=position, categories=list(categories))
        for norm, position, categories in default_column_order()
    )


class Migration(migrations.Migration):
    dependencies = [("license", "0059_pivotnormcolumns")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
