from unittest.mock import Mock

import requests

from apps.license.services.dgft_ownership import (
    DGFT_URL,
    fetch_scrip_ownership,
)


def _successful_response(status_code=200):
    response = Mock(spec=requests.Response)
    response.status_code = status_code
    response.raise_for_status.return_value = None
    return response


def _fetch(**overrides):
    payload = {
        "scrip_number": "SCRIP-1",
        "scrip_issue_date": "01/01/2026",
        "iec_number": "IEC123",
        "app_id": "204000000",
        "session_id": "SESSION",
        "csrf_token": "CSRF",
    }
    payload.update(overrides)
    return fetch_scrip_ownership(**payload)


def _backoff_delays(sleep):
    # The service also sleeps a sub-2s jitter before each retry; only the backoff delays are asserted.
    return [c.args[0] for c in sleep.call_args_list if c.args[0] >= 5]


def test_fetch_scrip_ownership_posts_sanitized_payload(monkeypatch):
    response = _successful_response()
    post = Mock(return_value=response)
    monkeypatch.setattr("apps.license.services.dgft_ownership.requests.Session.post", post)

    result = _fetch(
        scrip_number=" SCRIP-1 ",
        proxy=" http://proxy.example:8080 ",
        aws_alb=" AWSCOOKIE ",
    )

    assert result is response
    post.assert_called_once()
    _, kwargs = post.call_args
    assert post.call_args.args == (DGFT_URL,)
    assert kwargs["data"]["scripNumber"] == "SCRIP-1"
    assert kwargs["cookies"]["JSESSIONID"] == "SESSION"
    assert kwargs["cookies"]["AWSALB"] == "AWSCOOKIE"
    assert kwargs["params"]["_csrf"] == "CSRF"
    assert kwargs["proxies"] == {
        "http": "http://proxy.example:8080",
        "https": "http://proxy.example:8080",
    }


def test_fetch_scrip_ownership_uses_proxy_environment(monkeypatch):
    response = _successful_response()
    post = Mock(return_value=response)
    monkeypatch.setattr("apps.license.services.dgft_ownership.requests.Session.post", post)
    monkeypatch.setenv("DGFT_PROXY", " socks5://127.0.0.1:1080 ")

    result = _fetch(proxy=None)

    assert result is response
    assert post.call_args.kwargs["proxies"] == {
        "http": "socks5://127.0.0.1:1080",
        "https": "socks5://127.0.0.1:1080",
    }


def test_fetch_scrip_ownership_missing_required_value_skips_network(monkeypatch):
    post = Mock()
    monkeypatch.setattr("apps.license.services.dgft_ownership.requests.Session.post", post)

    result = _fetch(session_id="   ")

    assert result is None
    post.assert_not_called()


def test_fetch_scrip_ownership_retries_rate_limit(monkeypatch):
    rate_limited = _successful_response(status_code=429)
    success = _successful_response(status_code=200)
    post = Mock(side_effect=[rate_limited, success])
    sleep = Mock()
    monkeypatch.setattr("apps.license.services.dgft_ownership.requests.Session.post", post)
    monkeypatch.setattr("apps.license.services.dgft_ownership.time.sleep", sleep)

    result = _fetch()

    assert result is success
    assert post.call_count == 2
    assert _backoff_delays(sleep) == [5]


def test_fetch_scrip_ownership_returns_none_after_request_errors(monkeypatch):
    post = Mock(side_effect=requests.Timeout("timed out"))
    sleep = Mock()
    monkeypatch.setattr("apps.license.services.dgft_ownership.requests.Session.post", post)
    monkeypatch.setattr("apps.license.services.dgft_ownership.time.sleep", sleep)

    result = _fetch()

    assert result is None
    assert post.call_count == 4
    assert _backoff_delays(sleep) == [5, 10, 20]


# ---- T-K01 characterization: DGFT safety envelope (mocks only, no network) ----
import threading  # noqa: E402

import pytest  # noqa: E402
from django.core.cache import cache  # noqa: E402

from apps.license.services import dgft_ownership as svc  # noqa: E402


@pytest.fixture(autouse=True)
def _dispatch_open(settings):
    settings.DGFT_LIVE_DISPATCH_ENABLED = True
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "dgft-test"}}
    cache.delete(svc.SUSPENDED_CACHE_KEY)
    yield
    cache.delete(svc.SUSPENDED_CACHE_KEY)


def _patch(monkeypatch, post, sleep=None):
    monkeypatch.setattr("apps.license.services.dgft_ownership.requests.Session.post", post)
    monkeypatch.setattr("apps.license.services.dgft_ownership.time.sleep", sleep or Mock())


def test_gate_default_is_closed_and_blocks_network(monkeypatch, settings):
    from django.conf import settings as real

    assert real.DGFT_LIVE_DISPATCH_ENABLED is True  # fixture override
    settings.DGFT_LIVE_DISPATCH_ENABLED = False
    post = Mock()
    _patch(monkeypatch, post)
    assert _fetch() is None
    post.assert_not_called()


def test_gate_setting_default_false_without_env(monkeypatch):
    import importlib
    import lmanagement.settings as s

    monkeypatch.delenv("DGFT_LIVE_DISPATCH_ENABLED", raising=False)
    assert importlib.reload(s).DGFT_LIVE_DISPATCH_ENABLED is False


def test_403_suspends_dispatch_without_retry_and_stays_suspended(monkeypatch):
    post = Mock(return_value=_successful_response(status_code=403))
    _patch(monkeypatch, post)
    assert _fetch() is None
    assert post.call_count == 1  # no retry on 403
    state = svc.dispatch_suspension()
    assert state and "403" in state["reason"]
    # further calls make no network request (no automatic resume)
    assert _fetch() is None
    assert post.call_count == 1
    assert "suspended" in svc.dispatch_blocked_reason()
    svc.resume_dgft_dispatch()  # explicit operator resume only
    assert svc.dispatch_suspension() is None


def test_4xx_other_is_not_retried_and_does_not_suspend(monkeypatch):
    post = Mock(return_value=_successful_response(status_code=404))
    _patch(monkeypatch, post)
    assert _fetch() is None
    assert post.call_count == 1
    assert svc.dispatch_suspension() is None


def test_5xx_retries_with_backoff_then_gives_up(monkeypatch):
    post = Mock(return_value=_successful_response(status_code=503))
    sleep = Mock()
    _patch(monkeypatch, post, sleep)
    assert _fetch() is None
    assert post.call_count == 4
    assert _backoff_delays(sleep) == [5, 10, 20]


def test_user_agent_is_not_rotated(monkeypatch):
    post = Mock(return_value=_successful_response())
    _patch(monkeypatch, post)
    _fetch()
    assert not hasattr(svc, "USER_AGENTS")


def test_limits_are_five_slots_and_quarter_second_spacing():
    assert svc.MAX_CONCURRENT_REQUESTS == 5
    assert svc.MIN_REQUEST_SPACING_SECONDS == 0.25


def test_spacing_enforced_between_dispatches(monkeypatch):
    sleep = Mock()
    monkeypatch.setattr(svc.time, "sleep", sleep)
    monkeypatch.setattr(svc.time, "monotonic", lambda: 100.0)
    svc._last_dispatch[0] = 100.0
    svc._wait_for_spacing()
    assert sleep.call_args.args[0] == pytest.approx(0.25)


def test_concurrency_never_exceeds_five(monkeypatch):
    lock, state = threading.Lock(), {"cur": 0, "max": 0}
    release = threading.Event()

    def post(*a, **k):
        with lock:
            state["cur"] += 1
            state["max"] = max(state["max"], state["cur"])
        release.wait(0.3)
        with lock:
            state["cur"] -= 1
        return _successful_response()

    monkeypatch.setattr(svc, "MIN_REQUEST_SPACING_SECONDS", 0)
    monkeypatch.setattr(svc.requests.Session, "post", lambda self, *a, **k: post())
    threads = [threading.Thread(target=_fetch) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert 1 < state["max"] <= 5


def test_refetch_is_idempotent_read_only(monkeypatch):
    post = Mock(return_value=_successful_response())
    _patch(monkeypatch, post)
    first, second = _fetch(), _fetch()
    assert first is second or first.status_code == second.status_code == 200
    assert post.call_count == 2
