from types import SimpleNamespace

import pytest

from apps.license.services import planning_actual_target_mapping as m


def _usage(target=None):
    return SimpleNamespace(planning_target_item_id=target, planning_mapping_status="", planning_mapping_source="")


def _resolve(monkeypatch, ids):
    monkeypatch.setattr(m, "resolve_targets_for_source", lambda s: m.TargetResolution(tuple(ids)))


@pytest.mark.parametrize("ids,target,status,source,final", [
    ([7], None, "MAPPED_DETERMINISTIC", "UNIQUE_TARGET", 7),
    ([7, 8], None, "UNMAPPED_AMBIGUOUS", "", None),
    ([], None, "UNMAPPED_NO_TARGET", "", None),
    ([7, 8], 8, "MAPPED_EXPLICIT", "USER_SELECTED", 8),
    ([7, 8], 99, "INVALID_PERSISTED_TARGET", "", 99),  # kept for audit, never reconciled
])
def test_apply_deterministic_target_mapping(monkeypatch, ids, target, status, source, final):
    _resolve(monkeypatch, ids)
    u = _usage(target)
    m.apply_deterministic_target_mapping(u, object())
    assert (u.planning_mapping_status, u.planning_mapping_source, u.planning_target_item_id) == (status, source, final)


def test_validate_explicit_target(monkeypatch):
    _resolve(monkeypatch, [7, 8])
    assert m.validate_explicit_target(object(), 8).target_ids == (7, 8)
    with pytest.raises(ValueError):
        m.validate_explicit_target(object(), 99)
