import datetime

from apps.license.api.serializers.incentive import SionPlanningRuleSerializer


def test_effective_from_is_iso_out_and_accepts_both_formats_in():
    f = SionPlanningRuleSerializer().fields["effective_from"]
    assert f.to_representation(datetime.date(2026, 12, 21)) == "2026-12-21"
    assert f.to_internal_value("21-12-2026") == datetime.date(2026, 12, 21)
    assert f.to_internal_value("2026-12-21") == datetime.date(2026, 12, 21)
