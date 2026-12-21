"""E132 Cheese rate switch: $7.00 (legacy rule) -> $5.50 (versioned rule, effective_from)."""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.core.models import (
    CompanyModel, HSCodeModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel,
)
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel,
    LicenseItemPlan, SionPlanningPercentageRow, SionPlanningRule,
)


def _expression():
    return {"operator": "AND", "conditions": [
        {"operator": "OR", "conditions": [
            {"field": "HSN", "comparator": "STARTS_WITH", "value": "0406"},
            {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "0406"},
        ]},
        {"operator": "OR", "conditions": [
            {"field": "HSN", "comparator": "STARTS_WITH", "value": "1513"},
            {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "1513"},
        ]},
        {"field": "PRODUCT_DESCRIPTION", "comparator": "NOT_CONTAINS", "value": "CHEESE"},
    ]}


def _split_rule(sion, name, priority, cheese_rate, pko, cheese, *, active, effective_from=None):
    rule = SionPlanningRule.objects.create(
        sion=sion, name=name, strategy="SPLIT_BY_PERCENT", priority=priority,
        max_unit_price=Decimal("7.00"), unit="KG", is_active=active,
        effective_from=effective_from, expression=_expression(),
    )
    SionPlanningPercentageRow.objects.create(
        rule=rule, import_item=pko, percentage=Decimal("40.00"),
        unit_price=Decimal("1.80"), priority=1,
    )
    SionPlanningPercentageRow.objects.create(
        rule=rule, import_item=cheese, percentage=Decimal("60.00"),
        unit_price=Decimal(cheese_rate), priority=2,
    )
    return rule


def _plan(scenario):
    head = HeadSIONNormsModel.objects.create(name="E132 rate switch")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="E132", is_active=True)
    pko = ItemNameModel.objects.create(name="PKO - E132", sion_norm_class=sion)
    cheese = ItemNameModel.objects.create(
        name="CHEESE CREAM BUTTER AND FATS - E132", sion_norm_class=sion,
    )
    old, new = scenario(sion, pko, cheese)
    oil_hs = HSCodeModel.objects.create(
        hs_code="15132900", product_description="Vegetable oil", unit="KG",
    )
    company = CompanyModel.objects.create(iec="E132SW0001", name="E132 Switch Co")
    lic = LicenseDetailsModel.objects.create(
        exporter=company, license_number="E132-SWITCH-001",
        license_date=date.today(), license_expiry_date=date.today() + timedelta(days=30),
    )
    LicenseExportItemModel.objects.create(license=lic, norm_class=sion, cif_fc=Decimal("1000.00"))
    with patch("apps.license.tasks.dispatch_replan_requests.delay"):
        imp = LicenseImportItemsModel.objects.create(
            license=lic, serial_number=1, hs_code=oil_hs,
            description="Vegetable Oil Dairy 0406", unit="KG",
            quantity=Decimal("100.000"), available_quantity=Decimal("100.000"),
            cif_fc=Decimal("1000.00"),
        )
    from apps.license.models import LicenseReplanRequest
    from apps.license.tasks import replan_license_task
    request = LicenseReplanRequest.objects.get(license=lic)
    result = replan_license_task.run(request.pk)
    assert result["status"] == LicenseReplanRequest.STATUS_SUCCEEDED, result
    plans = {
        p.item_name.name: p for p in LicenseItemPlan.objects.filter(license=lic).select_related("item_name")
    }
    return plans, old, new, imp


@pytest.mark.django_db
def test_new_versioned_rule_from_effective_date_plans_cheese_at_5_50(
    django_capture_on_commit_callbacks,
):
    def scenario(sion, pko, cheese):
        # Rule 58 analogue: deactivated, history preserved; replacement is dated today.
        old = _split_rule(sion, "VEG OIL v1", 2, "7.00", pko, cheese, active=False)
        new = _split_rule(sion, "VEG OIL v2 $5.50", 2, "5.50", pko, cheese,
                          active=True, effective_from=date.today())
        return old, new

    with django_capture_on_commit_callbacks(execute=False):
        plans, old, new, imp = _plan(scenario)
    cheese = plans["CHEESE CREAM BUTTER AND FATS - E132"]
    pko = plans["PKO - E132"]
    assert cheese.planning_rule_id == new.pk
    assert cheese.unit_price == Decimal("5.50")
    assert cheese.planned_quantity == Decimal("60.000")
    assert cheese.planned_cif_fc == Decimal("330.00")
    assert pko.planned_quantity == Decimal("40.000")
    assert pko.planned_cif_fc == Decimal("72.00")
    old.refresh_from_db()
    assert old.is_active is False
    assert not LicenseItemPlan.objects.filter(planning_rule=old).exists()


@pytest.mark.django_db
def test_future_dated_rule_is_ignored_and_legacy_rate_still_applies(
    django_capture_on_commit_callbacks,
):
    def scenario(sion, pko, cheese):
        old = _split_rule(sion, "VEG OIL v1", 2, "7.00", pko, cheese, active=True)
        new = _split_rule(sion, "VEG OIL v2 $5.50", 3, "5.50", pko, cheese,
                          active=True, effective_from=date.today() + timedelta(days=30))
        return old, new

    with django_capture_on_commit_callbacks(execute=False):
        plans, old, new, imp = _plan(scenario)
    cheese = plans["CHEESE CREAM BUTTER AND FATS - E132"]
    assert cheese.planning_rule_id == old.pk
    assert cheese.unit_price == Decimal("7.00")
