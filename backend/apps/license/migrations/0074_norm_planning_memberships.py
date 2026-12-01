"""Record the verified norm context of new planning allocations."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0022_item_name_norm_memberships"),
        ("license", "0073_norm_import_mapping"),
    ]

    operations = [
        migrations.AddField(
            model_name="licenseitemplan",
            name="norm_parent",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="planning_lines", to="core.itemnamenormmembership",
            ),
        ),
        migrations.AddField(
            model_name="licenseitemplan",
            name="child_membership",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="planning_lines", to="core.itemnamechildmembership",
            ),
        ),
        migrations.AddConstraint(
            model_name="licenseitemplan",
            constraint=models.CheckConstraint(
                condition=models.Q(norm_parent__isnull=True, child_membership__isnull=True)
                | models.Q(norm_parent__isnull=False, child_membership__isnull=False),
                name="license_plan_norm_memberships_paired",
            ),
        ),
    ]
