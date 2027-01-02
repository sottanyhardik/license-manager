"""Remove plan versioning (SION_PLAN_VERSIONING): reverses 0065.

Versioning runs are the only SionPlanningRun rows without a profile; they exist only if the (default-off) flag was
ever enabled, and are deleted so the profile/sion/profile_version columns can be NOT NULL again.
"""
import django.db.models.deletion
from django.db import migrations, models


def delete_versioning_runs(apps, schema_editor):
    apps.get_model("license", "SionPlanningRun").objects.filter(profile__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0020_drop_legacy_materialized_views"),
        ("license", "0065_plan_versioning"),
    ]

    operations = [
        migrations.RemoveField(model_name="licenseitemplan", name="run"),
        migrations.RemoveField(model_name="licenseitemplan", name="superseded_at"),
        migrations.RunPython(delete_versioning_runs, migrations.RunPython.noop),
        migrations.RemoveField(model_name="sionplanningrun", name="is_current"),
        migrations.RemoveField(model_name="sionplanningrun", name="license"),
        migrations.RemoveField(model_name="sionplanningrun", name="rule_fingerprint"),
        migrations.RemoveField(model_name="sionplanningrun", name="trigger"),
        migrations.AlterField(
            model_name="sionplanningrun", name="profile",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="runs", to="license.sionplanningprofile"),
        ),
        migrations.AlterField(model_name="sionplanningrun", name="profile_version", field=models.PositiveIntegerField()),
        migrations.AlterField(
            model_name="sionplanningrun", name="sion",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="planning_runs", to="core.sionnormclassmodel"),
        ),
    ]
