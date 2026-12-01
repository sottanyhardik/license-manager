from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("bill_of_entry", "0013_repair_boe_number_date_unique_constraint_columns"),
        ("core", "0021_item_name_parent"),
    ]

    operations = [
        migrations.AddField(
            model_name="rowdetails",
            name="attributed_sub_item",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="attributed_boe_rows", to="core.itemnamemodel",
            ),
        ),
        migrations.AddField(
            model_name="rowdetails",
            name="sub_item_attribution_exception",
            field=models.CharField(blank=True, default="", max_length=32),
        ),
    ]
