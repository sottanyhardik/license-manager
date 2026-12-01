from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("license", "0068_approval_additional_item_names")]

    operations = [
        migrations.AddField(
            model_name="licenseimportitemsmodel",
            name="mapping_reapproval_required",
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AddField(
            model_name="licenseimportitemsmodel",
            name="mapping_source_revision",
            field=models.PositiveIntegerField(default=0, editable=False),
        ),
    ]
