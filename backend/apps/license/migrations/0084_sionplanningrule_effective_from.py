from django.db import migrations, models


class Migration(migrations.Migration):
    """Nullable, additive column. NULL keeps legacy (always-effective) behaviour."""

    dependencies = [
        ("license", "0083_incentivelicense_add_seis"),
    ]

    operations = [
        migrations.AddField(
            model_name="sionplanningrule",
            name="effective_from",
            field=models.DateField(
                blank=True, db_index=True, null=True,
                help_text="First date this rule participates in planning. NULL = no date gate (legacy).",
            ),
        ),
    ]
