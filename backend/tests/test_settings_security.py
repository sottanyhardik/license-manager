"""Settings must not boot with the repository fallback SECRET_KEY on a server-like configuration.

Each case imports the settings module in a fresh interpreter. Every relevant variable is set explicitly, so values
from a local dotenv file (the process environment wins over it) cannot change the result.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
DEFAULT_KEY = "local-dev-only-secret-key-change-for-production-7f8e6d5c4b3a2910"
REAL_KEY = "unit-test-only-" + "k" * 40


def _boot(**env):
    base = {k: v for k, v in os.environ.items() if k not in {"PYTEST_CURRENT_TEST", "PYTEST_VERSION"}}
    base.update({"DJANGO_ENVIRONMENT": "development", "DEBUG": "False", "ALLOWED_HOSTS": "localhost"})
    base.update(env)
    return subprocess.run(
        [sys.executable, "-c", "import sys; sys.path.insert(0, '.'); import lmanagement.settings"],
        cwd=BACKEND, env=base, capture_output=True, text=True, timeout=120, check=False,
    )


def test_fallback_key_with_real_hosts_is_refused_even_without_production_flag():
    result = _boot(DJANGO_SECRET_KEY=DEFAULT_KEY, ALLOWED_HOSTS="app.example.com")
    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY" in result.stderr


def test_fallback_key_with_wildcard_host_is_refused():
    assert _boot(DJANGO_SECRET_KEY=DEFAULT_KEY, ALLOWED_HOSTS="*").returncode != 0


@pytest.mark.parametrize("hosts", ["localhost", "127.0.0.1,localhost", "testserver,localhost"])
def test_fallback_key_is_still_allowed_for_local_hosts(hosts):
    result = _boot(DJANGO_SECRET_KEY=DEFAULT_KEY, ALLOWED_HOSTS=hosts)
    assert result.returncode == 0, result.stderr[-500:]


def test_real_key_with_real_hosts_boots():
    result = _boot(DJANGO_SECRET_KEY=REAL_KEY, ALLOWED_HOSTS="app.example.com")
    assert result.returncode == 0, result.stderr[-500:]
