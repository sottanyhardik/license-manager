"""E132 Rule 80 "VEG OIL" (owner approval): Group 1 (CHEESE pool) 60% at $5.50/kg, Group 2 (PALM KERNEL OIL) 40% at $1.80/kg.

Ensures the rule and its two percentage rows exist; never alters an existing rule's expression, version or
priority, and never touches plans. Group 1 members (Cream, Butter, Sunflower Oil, Canola Oil) are the CHEESE
child memberships created by core.0023. Idempotent; reverse is a no-op (the rule is configuration).
"""
import datetime
from decimal import Decimal

from django.db import migrations

EXPRESSION = {"operator": "AND", "conditions": [
    {"operator": "OR", "conditions": [
        {"field": "HSN", "value": "0406", "comparator": "STARTS_WITH"},
        {"field": "PRODUCT_DESCRIPTION", "value": "0406", "comparator": "CONTAINS"}]},
    {"operator": "OR", "conditions": [
        {"field": "HSN", "value": "1513", "comparator": "STARTS_WITH"},
        {"field": "PRODUCT_DESCRIPTION", "value": "1513", "comparator": "CONTAINS"}]},
    {"field": "PRODUCT_DESCRIPTION", "value": "CHEESE", "comparator": "NOT_CONTAINS"}]}
ROWS = (("PALM KERNEL OIL", Decimal("40.00"), Decimal("1.80"), 0), ("CHEESE", Decimal("60.00"), Decimal("5.50"), 0))


def forwards(apps, schema_editor):
    Norm = apps.get_model("core", "SionNormClassModel")
    Item = apps.get_model("core", "ItemNameModel")
    Rule = apps.get_model("license", "SionPlanningRule")
    Row = apps.get_model("license", "SionPlanningPercentageRow") if _has(apps, "SionPlanningPercentageRow") else None
    norm = Norm.objects.filter(norm_class="E132").first()
    items = {name: Item.objects.filter(name=name).first() for name, *_ in ROWS}
    if norm is None or Row is None or not all(items.values()):
        return  # fresh database without E132 masters: nothing to configure yet
    rule = Rule.objects.filter(
        sion=norm, name="VEG OIL", strategy="SPLIT_BY_PERCENT", is_active=True,
    ).order_by("-version").first()  # the live rule only; inactive versions are history
    if rule is None:
        rule = Rule.objects.create(
            sion=norm, name="VEG OIL", strategy="SPLIT_BY_PERCENT", rule_type="PERCENTAGE_CAP", expression=EXPRESSION,
            max_unit_price=Decimal("5.50"), unit="kg", priority=4, is_active=True, version=1,
            effective_from=datetime.date(2026, 12, 21),
        )
    for name, percentage, price, priority in ROWS:
        Row.objects.update_or_create(
            rule=rule, import_item=items[name],
            defaults={"percentage": percentage, "unit_price": price, "priority": priority},
        )


def _has(apps, model_name):
    try:
        apps.get_model("license", model_name)
        return True
    except LookupError:
        return False


class Migration(migrations.Migration):
    dependencies = [("license", "0085_globalplanningjob_globalplanningjobitem"), ("core", "0023_e132_group1_item_memberships")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
