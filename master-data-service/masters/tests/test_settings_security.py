"""MDS settings: a production-mode process (DEBUG off, not under tests) must not use the fallback key or `*` hosts.

Each case imports mds.settings in a fresh interpreter with every relevant variable set explicitly.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

MDS = Path(__file__).resolve().parent.parent.parent
REAL_KEY = "unit-test-only-" + "k" * 40
_CLEARED = {"PYTEST_VERSION", "PYTEST_CURRENT_TEST", "MDS_TESTING", "ALLOWED_HOSTS", "SECRET_KEY", "DEBUG"}


def _boot(**env):
    base = {k: v for k, v in os.environ.items() if k not in _CLEARED}
    base.update({"DEBUG": "False"})
    base.update(env)
    code = "import sys; sys.path.insert(0, '.'); import mds.settings as s; print(','.join(s.ALLOWED_HOSTS))"
    return subprocess.run([sys.executable, "-c", code], cwd=MDS, env=base, capture_output=True, text=True, timeout=120, check=False)


def test_production_mode_refuses_the_fallback_secret_key():
    result = _boot(ALLOWED_HOSTS="mds.example.com")
    assert result.returncode != 0 and "SECRET_KEY" in result.stderr


def test_production_mode_refuses_wildcard_hosts():
    result = _boot(SECRET_KEY=REAL_KEY, ALLOWED_HOSTS="*")
    assert result.returncode != 0 and "ALLOWED_HOSTS" in result.stderr


def test_unset_hosts_default_is_local_only_not_wildcard():
    result = _boot(SECRET_KEY=REAL_KEY)
    assert result.returncode == 0, result.stderr[-500:]
    assert result.stdout.strip().split(",") == ["localhost", "127.0.0.1"]


def test_production_mode_boots_with_real_key_and_hosts():
    result = _boot(SECRET_KEY=REAL_KEY, ALLOWED_HOSTS="mds.example.com")
    assert result.returncode == 0, result.stderr[-500:]


@pytest.mark.parametrize("flag", [{"DEBUG": "True"}, {"MDS_TESTING": "1"}])
def test_dev_and_test_modes_keep_the_fallbacks(flag):
    result = _boot(**flag)
    assert result.returncode == 0, result.stderr[-500:]
    assert result.stdout.strip() == "*"  # unset hosts remain permissive in dev/test only
