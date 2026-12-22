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
