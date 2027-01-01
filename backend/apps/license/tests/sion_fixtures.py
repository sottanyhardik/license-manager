"""Shared fixtures for the SION-unification tests (helpers, not a test module)."""
from decimal import Decimal

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import SionPlanningPercentageRow, SionPlanningRule


def make_e132_veg_oil_split(norm="E132", pko_pct="40", cheese_pct="60", active=True):
    """Mirrors live rule 58 (VEG OIL, SPLIT_BY_PERCENT, PKO 40 @1.80 / CHEESE 60 @7.00).

    Rules 80/69/81 from the task text do not exist in repo data; see docs/sion-unification/03.
    """
    head, _ = HeadSIONNormsModel.objects.get_or_create(name="Sion fixture head")
    sion, _ = SionNormClassModel.objects.get_or_create(head_norm=head, norm_class=norm, defaults={"is_active": True})
    pko, _ = ItemNameModel.objects.get_or_create(name="PALM KERNEL OIL", defaults={"is_active": True})
    cheese, _ = ItemNameModel.objects.get_or_create(name="CHEESE", defaults={"is_active": True})
    rule = SionPlanningRule.objects.create(
        sion=sion, name="VEG OIL", unit="KG", max_unit_price=Decimal("7.00"), priority=5, is_active=active,
        strategy="SPLIT_BY_PERCENT", import_item=pko,
        expression={"operator": "OR", "conditions": [
            {"field": "HSN", "comparator": "STARTS_WITH", "value": "1513"},
            {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "vegetable oil"},
        ]},
    )
    SionPlanningPercentageRow.objects.create(rule=rule, import_item=pko, percentage=Decimal(pko_pct),
                                             unit_price=Decimal("1.80"), priority=0)
    SionPlanningPercentageRow.objects.create(rule=rule, import_item=cheese, percentage=Decimal(cheese_pct),
                                             unit_price=Decimal("7.00"), priority=1)
    return rule
