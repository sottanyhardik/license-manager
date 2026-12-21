from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import SionPlanningRule


def _sion():
    head = HeadSIONNormsModel.objects.create(name="EF head")
    return SionNormClassModel.objects.create(head_norm=head, norm_class="E132", is_active=True)


def _rule(sion, name, priority, **kw):
    return SionPlanningRule.objects.create(
        sion=sion, name=name, priority=priority, max_unit_price=Decimal("5.50"),
        unit="KG", is_active=True, expression={}, **kw,
    )


@pytest.mark.django_db
def test_effective_on_null_past_future_and_boundary():
    sion = _sion()
    legacy = _rule(sion, "legacy", 1)
    past = _rule(sion, "past", 2, effective_from=date(2026, 1, 1))
    today = _rule(sion, "today", 3, effective_from=date(2026, 12, 21))
    future = _rule(sion, "future", 4, effective_from=date(2027, 1, 1))
    got = set(SionPlanningRule.objects.effective_on(date(2026, 12, 21)).values_list("pk", flat=True))
    assert got == {legacy.pk, past.pk, today.pk}
    assert future.pk not in got
    assert future.pk in set(SionPlanningRule.objects.effective_on(date(2027, 1, 1)).values_list("pk", flat=True))


@pytest.mark.django_db
def test_future_rule_excluded_from_planning_selection_and_legacy_unchanged():
    from apps.license.services.sion_rule_engine import SionRulePlanningService
    sion = _sion()
    legacy = _rule(sion, "legacy", 1)
    _rule(sion, "future", 2, effective_from=date.today() + timedelta(days=30))
    assert [r.pk for r in SionRulePlanningService._saved_rules(sion)] == [legacy.pk]


@pytest.mark.django_db
def test_reresolve_command_dry_run_default_writes_nothing():
    out = StringIO()
    call_command("reresolve_unmapped_actual_targets", stdout=out)
    assert "DRY-RUN (no writes)" in out.getvalue()


@pytest.mark.django_db
def test_resolve_parent_unique_split_and_none(monkeypatch):
    from types import SimpleNamespace
    from apps.license.management.commands import reresolve_unmapped_actual_targets as cmd
    from apps.license.services import planning_actual_target_mapping as m

    def fake(source, cache=None):
        return m.TargetResolution(source.targets)

    monkeypatch.setattr(m, "resolve_targets_for_source", fake)
    row = lambda pk, t: SimpleNamespace(sr_number=SimpleNamespace(pk=pk, targets=t))
    assert cmd.resolve_parent([row(1, (7,)), row(2, (7,))], {})[:2] == (7, "RESOLVED_UNIQUE")
    assert cmd.resolve_parent([row(1, (7, 8))], {})[:2] == (None, "SPLIT_MULTIPLE_CANDIDATES")
    assert cmd.resolve_parent([row(1, ())], {})[:2] == (None, "NO_CANDIDATE")
    assert cmd.resolve_parent([row(1, (7,)), row(2, (8,))], {})[:2] == (None, "MIXED_TARGETS")
    assert cmd.resolve_parent([], {})[:2] == (None, "NO_SOURCE_ROWS")
