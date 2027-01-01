from django.db import migrations, models


def collapse_versions(apps, schema_editor):
    """Keep only the latest version of each rule; repoint plan lines to it."""
    Rule = apps.get_model("license", "SionPlanningRule")
    Line = apps.get_model("license", "LicenseItemPlan")
    groups = {}
    for rule in Rule.objects.order_by("version", "pk").iterator():
        key = (rule.sion_id, rule.stable_key) if rule.stable_key else (rule.sion_id, "name", rule.name)
        groups.setdefault(key, []).append(rule)
    for rules in groups.values():
        keeper, stale = rules[-1], [r.pk for r in rules[:-1]]
        if stale:
            Line.objects.filter(planning_rule_id__in=stale).update(planning_rule_id=keeper.pk)
            Rule.objects.filter(pk__in=stale).delete()  # child rows cascade
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER TABLE


class Migration(migrations.Migration):
    dependencies = [("license", "0060_seed_pivot_norm_columns")]
    operations = [
        migrations.RunPython(collapse_versions, migrations.RunPython.noop),
        migrations.RemoveConstraint("sionplanningrule", "uniq_sion_rule_stable_key_version"),
        migrations.RemoveConstraint("sionplanningrule", "uniq_sion_planning_rule_version"),
        migrations.RemoveField("sionplanningrule", "version"),
        migrations.RemoveField("licenseitemplan", "planning_rule_version"),
        migrations.AlterModelOptions("sionplanningrule", options={"ordering": ("sion_id", "priority", "name", "pk")}),
        migrations.AddConstraint("sionplanningrule", models.UniqueConstraint(
            fields=("sion", "stable_key"), condition=models.Q(stable_key__isnull=False),
            name="uniq_sion_rule_stable_key")),
        migrations.AddConstraint("sionplanningrule", models.UniqueConstraint(
            fields=("sion", "name"), condition=models.Q(stable_key__isnull=True),
            name="uniq_sion_planning_rule_name")),
    ]
