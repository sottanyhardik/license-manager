"""Drop the legacy materialized views (audit C2/C2b; owner-approved 2027-01-01).

They were never refreshed or read at runtime and computed balances incorrectly (INR subtracted from USD, join fan-out).
Reversible: the reverse re-creates them from `apps.core.materialized_views` exactly as core.0003 did.
"""
from django.db import migrations


def _drop(apps, schema_editor):
    from apps.core.materialized_views import drop_materialized_views
    drop_materialized_views()


def _create(apps, schema_editor):
    from apps.core.materialized_views import create_materialized_views
    create_materialized_views()


class Migration(migrations.Migration):
    dependencies = [("core", "0019_increase_natural_key_length_to_2000")]
    operations = [migrations.RunPython(_drop, reverse_code=_create)]
