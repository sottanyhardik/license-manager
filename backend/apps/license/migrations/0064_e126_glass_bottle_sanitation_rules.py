from django.db import migrations

# (rule name, item name, expression). Mirrors the generic classifier rules in
# product_classification.py so the E126 pivot categories are plannable.
RULES = [
    ("GLASS BOTTLE", "GLASS BOTTLE", 7, {"operator": "OR", "conditions": [
        {"field": "HSN", "value": "7010", "comparator": "STARTS_WITH"},
        {"field": "PRODUCT_DESCRIPTION", "value": "7010", "comparator": "CONTAINS"}]}),
    ("SANITATION", "SANITATION AND CLEANING CHEMICALS", 8,
     {"field": "PRODUCT_DESCRIPTION", "value": "sanitation", "comparator": "CONTAINS"}),
]


def forwards(apps, schema_editor):
    Sion = apps.get_model("core", "SionNormClassModel")
    Item = apps.get_model("core", "ItemNameModel")
    Rule = apps.get_model("license", "SionPlanningRule")
    sion = Sion.objects.filter(norm_class="E126").first()
    if sion is None:
        return
    for name, item_name, priority, expression in RULES:
        item, _ = Item.objects.get_or_create(
            name=item_name,
            defaults={"sion_norm_class": sion, "normalized_name": item_name, "display_order": 13},
        )
        item.norms.add(sion)
        Rule.objects.get_or_create(
            sion=sion, name=name,
            defaults={"import_item": item, "expression": expression, "max_unit_price": 0,
                      "unit": "kg", "priority": priority, "is_active": True},
        )


def backwards(apps, schema_editor):
    Rule = apps.get_model("license", "SionPlanningRule")
    Rule.objects.filter(sion__norm_class="E126", name__in=[r[0] for r in RULES]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("license", "0063_pivot_columns_palm_kernel_oil"),
        ("core", "0020_drop_legacy_materialized_views"),
    ]
    operations = [migrations.RunPython(forwards, backwards)]
