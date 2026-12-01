from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("bill_of_entry", "0014_rowdetails_attributed_sub_item"),
        ("core", "0022_item_name_norm_memberships"),
    ]

    operations = [
        migrations.AddField(
            model_name="rowdetails",
            name="child_membership",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="boe_rows", to="core.itemnamechildmembership",
            ),
        ),
    ]
