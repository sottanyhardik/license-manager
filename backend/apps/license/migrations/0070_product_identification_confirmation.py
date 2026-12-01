import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("license", "0069_mapping_reapproval"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProductIdentificationConfirmation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("boe", "BOE"), ("allotment", "Allotment")], max_length=9)),
                ("row_id", models.PositiveBigIntegerField()),
                ("document_id", models.PositiveBigIntegerField()),
                ("import_item_id", models.PositiveBigIntegerField()),
                ("source_revision", models.PositiveIntegerField()),
                ("approval", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                               to="license.importitemmappingapproval")),
                ("approval_version", models.PositiveIntegerField()),
                ("confirmed_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                   related_name="+", to=settings.AUTH_USER_MODEL)),
                ("confirmed_on", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("kind", "row_id", "document_id", "import_item_id", "source_revision", "approval", "approval_version"),
                        name="uniq_product_confirmation_revision",
                    ),
                ],
            },
        ),
    ]
