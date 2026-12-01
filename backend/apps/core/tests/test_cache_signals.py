import pytest
from django.apps import apps
from django.db import transaction
from django.db.models.signals import post_save

from apps.core import cache_signals, cache_utils
from apps.core.models import CompanyModel


@pytest.mark.django_db
def test_disable_cache_invalidation_temporarily_disconnects_registered_receivers(monkeypatch):
    invalidated_patterns = []

    monkeypatch.setattr(
        cache_signals,
        "invalidate_cache",
        invalidated_patterns.append,
    )

    company = CompanyModel(iec="IEC1234567", name="Acme")

    post_save.send(sender=CompanyModel, instance=company, created=True)
    assert invalidated_patterns == [
        "view:company*",
        "view:license*company*",
        "view:boe*company*",
        "view:allotment*company*",
    ]


    invalidated_patterns.clear()
    with cache_signals.disable_cache_invalidation():
        post_save.send(sender=CompanyModel, instance=company, created=False)
    assert invalidated_patterns == []

    post_save.send(sender=CompanyModel, instance=company, created=False)
    assert invalidated_patterns == [
        "view:company*",
        "view:license*company*",
        "view:boe*company*",
        "view:allotment*company*",
    ]


@pytest.mark.django_db
def test_item_pivot_dependencies_invalidate_only_on_commit(monkeypatch, django_capture_on_commit_callbacks):
    calls = []
    monkeypatch.setattr(cache_utils, "invalidate_cache", calls.append)
    plan = apps.get_model("license", "LicenseItemPlan")
    allocation = apps.get_model("reconciliation", "BOEAllotmentAllocation")

    with django_capture_on_commit_callbacks(execute=True):
        post_save.send(sender=plan, instance=plan(), created=True, using="default")
        post_save.send(sender=allocation, instance=allocation(), created=True, using="default", raw=False)
        with pytest.raises(ValueError), transaction.atomic():
            post_save.send(sender=plan, instance=plan(), created=False, using="default")
            raise ValueError("rolled back")
        assert calls == []

    assert calls == ["view:item_pivot*", "view:item_pivot*"]
