"""The example projects in examples/ (the docs' tutorial and the component gallery) pass their own tests."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.mark.parametrize("name", ["books", "gallery", "livechat", "places"])
def test_example_project(name, tmp_path):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("MOBIX_SETTINGS_MODULE", None)
    env.pop("MOBIX_PROJECT_DIR", None)
    out = subprocess.run([sys.executable, "manage.py", "test"], cwd=EXAMPLES / name, env=env,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "OK" in out.stdout + out.stderr
