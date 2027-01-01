"""Fixture mirroring the stored E132 rules 39 / 58 / 69 (expressions copied from the dev DB, read-only)."""
from decimal import Decimal

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import SionPlanningPercentageRow, SionPlanningRule


def _hsn_or_desc(code, negate=False):
    s, c = ("NOT_STARTS_WITH", "NOT_CONTAINS") if negate else ("STARTS_WITH", "CONTAINS")
    return {"operator": "OR", "conditions": [
        {"field": "HSN", "value": code, "comparator": s},
        {"field": "PRODUCT_DESCRIPTION", "value": code, "comparator": c}]}


EXPR_39 = {"operator": "AND", "conditions": [
    {"operator": "AND", "conditions": [
        {"field": "HSN", "value": "0406", "comparator": "STARTS_WITH"},
        {"field": "PRODUCT_DESCRIPTION", "value": "0406", "comparator": "CONTAINS"}]},
    {"field": "PRODUCT_DESCRIPTION", "value": "CHEESE", "comparator": "CONTAINS"}]}
EXPR_58 = {"operator": "AND", "conditions": [
    _hsn_or_desc("0406"), _hsn_or_desc("1513"),
    {"field": "PRODUCT_DESCRIPTION", "value": "CHEESE", "comparator": "NOT_CONTAINS"}]}
EXPR_69 = {"operator": "AND", "conditions": [_hsn_or_desc("0406", negate=True), _hsn_or_desc("1513")]}


def make_e132_real_rules():
    head, _ = HeadSIONNormsModel.objects.get_or_create(name="E132 real-rules head")
    sion, _ = SionNormClassModel.objects.get_or_create(head_norm=head, norm_class="E132", defaults={"is_active": True})
    pko, _ = ItemNameModel.objects.get_or_create(name="PALM KERNEL OIL", defaults={"is_active": True})
    cheese, _ = ItemNameModel.objects.get_or_create(name="CHEESE", defaults={"is_active": True})

    def mk(name, prio, expr, item, **kw):
        kw.setdefault("max_unit_price", Decimal("7.00"))
        return SionPlanningRule.objects.create(sion=sion, name=name, unit="KG", priority=prio, is_active=True,
                                               expression=expr, import_item=item, **kw)

    r39 = mk("CHEESE", 4, EXPR_39, cheese, rule_type="PERCENTAGE_CAP")
    r58 = mk("VEG OIL", 5, EXPR_58, pko, strategy="SPLIT_BY_PERCENT")
    r69 = mk("PALM KERNEL OIL", 7, EXPR_69, pko, max_unit_price=Decimal("1.80"))
    SionPlanningPercentageRow.objects.create(rule=r58, import_item=pko, percentage=Decimal("40"),
                                             unit_price=Decimal("1.80"), priority=0)
    SionPlanningPercentageRow.objects.create(rule=r58, import_item=cheese, percentage=Decimal("60"),
                                             unit_price=Decimal("7.00"), priority=1)
    return r39, r58, r69
