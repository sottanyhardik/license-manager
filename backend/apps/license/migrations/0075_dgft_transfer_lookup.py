from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("license", "0074_norm_planning_memberships")]

    operations = [
        migrations.AddField(
            model_name="licenseownership",
            name="dgft_transfer_lookup",
            field=models.CharField(blank=True, default="", max_length=16),
        ),
    ]
