from django.db import migrations


def seed(apps, schema_editor):
    """Copy the code defaults (E5, A3627, C969) into the editable rule table, once."""
    from apps.license.services.pivot_rule_defaults import default_rules

    Rule = apps.get_model("license", "PivotCategoryRule")
    if Rule.objects.exists():
        return
    Rule.objects.bulk_create(
        Rule(
            norm_scope=r.norm_scope, stage=r.stage, priority=r.priority, category=r.category,
            outcome=r.outcome, resolution=r.resolution, condition=r.condition, key=r.key,
            reason=r.reason, multi_signals=list(r.multi_signals), sort_order=r.sort_order,
        )
        for r in default_rules()
    )


class Migration(migrations.Migration):
    dependencies = [("license", "0057_pivotcategoryrule")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
