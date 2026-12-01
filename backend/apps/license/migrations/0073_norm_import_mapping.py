import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0022_item_name_norm_memberships"),
        ("license", "0072_operational_planning_item"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="licenseimportitemsmodel",
            name="confirmed_norm_parent",
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="confirmed_import_items", to="core.itemnamenormmembership"),
        ),
        migrations.CreateModel(
            name="NormImportApproval",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("description_hash", models.CharField(max_length=64)),
                ("description", models.TextField()),
                ("hsn", models.CharField(max_length=20)),
                ("approved_on", models.DateTimeField(auto_now_add=True)),
                ("approved_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("norm", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.sionnormclassmodel")),
                ("norm_parent", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.itemnamenormmembership")),
            ],
            options={"constraints": [models.UniqueConstraint(
                fields=("norm", "description_hash", "hsn"), name="unique_norm_exact_import_approval",
            )]},
        ),
    ]
