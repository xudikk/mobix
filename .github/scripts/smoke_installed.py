"""Starts every project template from the INSTALLED Mobix (a wheel in a fresh venv), headless.

The tests run from the repository, where every file is present; this catches a file that the
wheel leaves out (0.7.0 shipped without mobix/render/icons.txt and its shop screen failed).

    python smoke_installed.py WORKDIR
"""
import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

import mobix

work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
assert "site-packages" in mobix.__file__, f"not the installed Mobix: {mobix.__file__}"
templates = sorted(p.name for p in (Path(mobix.__file__).parent / "templates").iterdir()
                   if p.is_dir() and not p.name.startswith("_"))
failed = []

for t in templates:
    name = f"smoke{t}"
    subprocess.run([sys.executable, "-m", "mobix", "new", name, "-t", t, "--id", f"dev.mobix.{name}"],
                   cwd=work, check=True, capture_output=True)
    code = f'''
import asyncio, logging, os, sys
errors = []
class H(logging.Handler):
    def emit(self, r):
        if r.levelno >= logging.ERROR: errors.append(self.format(r))
logging.getLogger().addHandler(H())
os.environ["MOBIX_SETTINGS_MODULE"] = "{name}.settings"
os.environ["MOBIX_RENDERER"] = "native"
sys.path.insert(0, os.getcwd())
async def main():
    from mobix.render.page import Session
    from mobix import app
    s = Session(lambda b: None, asyncio.get_running_loop(), {{"platform": "android"}})
    a = app.MobixApp(s.page); a.start(); s.flush()
    taps = [c for c in list(s.nodes.values()) if c.__dict__.get("on_tap") or c.__dict__.get("on_click")]
    for c in taps[:25]:
        if c._session is s:
            s.handle(["e", c._id, "tap" if c.__dict__.get("on_tap") else "click", None])
            await asyncio.sleep(0)
    await asyncio.sleep(0.6)
    print(len(s.nodes), "controls")
asyncio.run(main())
if errors:
    print("\\n".join(errors)); sys.exit(1)
'''
    r = subprocess.run([sys.executable, "-c", code], cwd=work / name, capture_output=True, text=True)
    status = "ok" if r.returncode == 0 else "FAILED"
    print(f"{t:10} {status}  {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''}")
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        failed.append(t)

sys.exit(1 if failed else 0)
