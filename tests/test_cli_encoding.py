"""The command line on a Windows console in an old code page (cp866, cp1252)."""

import os
import subprocess
import sys


def test_mobix_new_does_not_crash_on_an_old_code_page(tmp_path):
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    r = subprocess.run([sys.executable, "-m", "mobix", "new", "encdemo", "-t", "blank", "--id", "dev.mobix.enc"],
                       cwd=tmp_path, env=env, capture_output=True)
    assert r.returncode == 0, r.stderr.decode("cp1252", "replace")
    assert (tmp_path / "encdemo" / "manage.py").exists()
