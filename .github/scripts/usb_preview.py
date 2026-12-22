"""`mobix runserver --usb` with Mobix Preview on a running emulator: installs, opens, connects, reloads,
and comes back by itself after the server restarts.

    python usb_preview.py mobix-preview.apk
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mobix import __version__

apk = Path(sys.argv[1]).resolve()
cached = Path.home() / ".mobix" / "preview" / __version__ / "mobix-preview.apk"
cached.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(apk, cached)
work = Path(tempfile.mkdtemp())
subprocess.run(["mobix", "new", "shop", "-t", "shop"], cwd=work, check=True, stdout=subprocess.DEVNULL)
project = work / "shop"
log = work / "server.log"


def adb(*args):
    return subprocess.run(["adb", *args], capture_output=True, text=True).stdout


def start():
    return subprocess.Popen(["mobix", "runserver", "--usb", "--no-window", "--no-admin"], cwd=project,
                            env=dict(os.environ, PYTHONUNBUFFERED="1"), stdout=open(log, "a"), stderr=subprocess.STDOUT)


def wait(text, times=1, seconds=60):
    began = time.time()
    while log.read_text(errors="replace").count(text) < times:
        if time.time() - began > seconds:
            print(log.read_text(errors="replace")[-4000:])
            print(adb("logcat", "-d", "-t", "150"))
            raise SystemExit(f"never saw {text!r} x{times}")
        time.sleep(0.2)
    return time.time() - began


def on_screen():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    return re.findall(r'(?:text|content-desc)="([^"]+)"', adb("shell", "cat", "/sdcard/ui.xml"))


log.write_text("")
server = start()
try:
    print(f"connected after {wait('Phone connected', 1, 120):.1f} s (install included)")
    time.sleep(4)
    print("on the phone:", on_screen()[:12])
    views = next(p for p in project.rglob("views.py") if "Discover" in p.read_text())
    views.write_text(views.read_text().replace("Discover", "Reloaded"))
    print(f"reloaded after {wait('reloaded in'):.1f} s")
    server.terminate()
    server.wait(10)
    time.sleep(3)
    print("server stopped:", on_screen()[:4])
    server = start()
    print(f"connected again after {wait('Phone connected', 2, 60):.1f} s")
finally:
    server.terminate()
    print(log.read_text(errors="replace")[-1800:])
adb("uninstall", "dev.mobix.preview")
