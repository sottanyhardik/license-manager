import subprocess
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[4]
BACKEND_ROOT = PROJECT_ROOT / "backend"
PYTHON = BACKEND_ROOT / ".venv" / "bin" / "python"


def project_command_names():
    command_root = BACKEND_ROOT / "apps"
    return sorted(
        path.stem
        for path in command_root.glob("**/management/commands/*.py")
        if path.name != "__init__.py" and not path.stem.startswith("_")
    )


@pytest.mark.parametrize("command", project_command_names())
def test_project_management_command_help_exits_successfully(command):
    result = subprocess.run(
        [str(PYTHON), "manage.py", command, "--help"],
        cwd=BACKEND_ROOT,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
