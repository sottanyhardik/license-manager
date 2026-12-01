from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("allotment", "0015_plan_identity_to_business_dimensions"),
        ("core", "0022_item_name_norm_memberships"),
    ]

    operations = [
        migrations.AddField(
            model_name="allotmentitems",
            name="child_membership",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="allotment_rows", to="core.itemnamechildmembership",
            ),
        ),
    ]
