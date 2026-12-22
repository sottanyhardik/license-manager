"""Remove versioning from SION planning configuration (owner-approved, irreversible).

Rules, profiles, actions and output mappings are now edited in place. Data step:
for each (sion, stable_key) - or (sion, name) when stable_key is NULL - ONE rule row
is kept (active first, then highest version, then highest pk); plans and output
mappings of superseded rows are repointed to the keeper and the superseded rows are
deleted (their unit-value / percentage rows cascade). The reverse data step is a no-op:
deleted superseded versions are NOT restored (data loss by design).
"""
from collections import defaultdict

from django.db import migrations, models


def collapse_rule_versions(apps, schema_editor):
    Rule = apps.get_model("license", "SionPlanningRule")
    groups = defaultdict(list)
    for r in Rule.objects.all().order_by("pk"):
        key = (r.sion_id, "k", r.stable_key) if r.stable_key else (r.sion_id, "n", r.name)
        groups[key].append(r)

    keepers, losers = [], {}
    for rows in groups.values():
        keeper = max(rows, key=lambda r: (r.is_active, r.version, r.pk))
        keepers.append(keeper)
        for r in rows:
            if r.pk != keeper.pk:
                losers[r.pk] = keeper.pk

    seen = {}
    for k in keepers:  # keepers must satisfy the new (sion, name) and (sion, stable_key) uniques
        for ident in ((k.sion_id, "n", k.name), (k.sion_id, "k", k.stable_key) if k.stable_key else None):
            if ident is None:
                continue
            if ident in seen and seen[ident].pk != k.pk:
                raise RuntimeError(
                    f"Cannot remove planning versions: rules pk={seen[ident].pk} and pk={k.pk} "
                    f"collide on {ident}. Resolve manually before migrating."
                )
            seen[ident] = k

    related = [
        ro for ro in Rule._meta.related_objects
        if ro.one_to_many and ro.related_model is not Rule
        and ro.on_delete is not models.CASCADE
    ]
    for loser, keeper in losers.items():
        for ro in related:
            ro.related_model._default_manager.filter(**{ro.field.name: loser}).update(**{ro.field.name: keeper})
    Rule.objects.filter(pk__in=list(losers)).delete()
    print(f"\n  planning versions collapsed: kept {len(keepers)} rules, removed {len(losers)} superseded rows")


class Migration(migrations.Migration):

    dependencies = [("license", "0086_e132_rule80_group1_pool")]

    operations = [
        migrations.RunPython(collapse_rule_versions, migrations.RunPython.noop),
        # Flush deferred FK trigger events so the ALTERs below are allowed in the same transaction.
        migrations.RunSQL("SET CONSTRAINTS ALL IMMEDIATE", migrations.RunSQL.noop),
        migrations.RemoveConstraint(model_name="sionplanningrule", name="uniq_sion_rule_stable_key_version"),
        migrations.RemoveConstraint(model_name="sionplanningrule", name="uniq_sion_planning_rule_version"),
        migrations.RemoveConstraint(model_name="sionplanningprofile", name="sion_profile_version_gte_1"),
        migrations.RemoveConstraint(model_name="sionplanningaction", name="sion_action_version_gte_1"),
        migrations.RemoveConstraint(model_name="sionplanningoutputmapping", name="sion_mapping_version_gte_1"),
        migrations.AlterModelOptions(name="sionplanningrule", options={"ordering": ("sion_id", "priority", "name")}),
        migrations.AlterModelOptions(name="sionplanningprofile", options={"ordering": ("sion_id", "-is_active", "-pk")}),
        migrations.RemoveField(model_name="sionplanningrule", name="version"),
        migrations.RemoveField(model_name="sionplanningrule", name="effective_from"),
        migrations.RemoveField(model_name="sionplanningprofile", name="version"),
        migrations.RemoveField(model_name="sionplanningaction", name="version"),
        migrations.RemoveField(model_name="sionplanningoutputmapping", name="version"),
        migrations.RemoveField(model_name="licenseitemplan", name="planning_rule_version"),
        migrations.RemoveField(model_name="sionplanningrun", name="profile_version"),
        migrations.AddConstraint(
            model_name="sionplanningrule",
            constraint=models.UniqueConstraint(
                fields=("sion", "stable_key"), condition=models.Q(stable_key__isnull=False),
                name="uniq_sion_rule_stable_key",
            ),
        ),
        migrations.AddConstraint(
            model_name="sionplanningrule",
            constraint=models.UniqueConstraint(fields=("sion", "name"), name="uniq_sion_planning_rule_name"),
        ),
    ]
