"""examples/places in a running emulator: camera, files, location, notifications, web page, video, and an
update that renames a field while the person's data stays.

    python phone_features.py places-v1.apk places-v2.apk screenshots/

What the app prints (adb logcat -s python.stdout) proves each step; the screenshots are for looking at.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

from mobix import _net, cli
from mobix.conf import settings

V1, V2, SHOTS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
APP = "dev.mobix.places"
SHOTS.mkdir(exist_ok=True)
settings.configure(APP_ID=APP, APP_NAME="Places")
results = {}


def adb(*args, binary=False):
    out = subprocess.run(["adb", *args], capture_output=True, timeout=120).stdout
    return out if binary else out.decode("utf-8", "replace")


def screen():
    """[(text, x, y)] of what is on the screen."""
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    out = []
    for node in re.findall(r"<node [^>]+>", adb("shell", "cat", "/sdcard/ui.xml")):
        words = [w for w in re.findall(r' (?:text|content-desc|resource-id)="([^"]+)"', node)]
        x1, y1, x2, y2 = map(int, re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node).groups())
        out += [(w, (x1 + x2) // 2, (y1 + y2) // 2) for w in words]
    # A slow emulator: "Pixel Launcher isn't responding" lies over the app. One about the app itself stays: it is a failure.
    stuck = [t for t, _, _ in out if t.endswith("isn't responding")]
    wait = [(x, y) for t, x, y in out if t == "android:id/aerr_wait"]
    if stuck and wait and not stuck[0].startswith("Places"):
        print(f"   {stuck[0]} (the emulator): Wait", flush=True)
        adb("shell", "input", "tap", *map(str, wait[0]))
        time.sleep(1)
        return []
    return out


def tap(*wanted, seconds=20, whole=True):
    """Tap the first thing that says one of ``wanted``."""
    end = time.time() + seconds
    while time.time() < end:
        now = screen()
        for w in wanted:
            for text, x, y in now:
                if (text.lower() == w.lower()) if whole else (w.lower() in text.lower()):
                    adb("shell", "input", "tap", str(x), str(y))
                    time.sleep(0.7)
                    return text
        time.sleep(0.5)
    print("   on the screen:", [t for t, _, _ in screen()][:40])
    return None


def said(pattern, seconds=30):
    end = time.time() + seconds
    while True:
        m = re.findall(pattern, adb("logcat", "-d", "-s", "python.stdout", "python.stderr"))
        if m or time.time() > end:
            return m[-1] if m else None
        time.sleep(0.5)


def shot(name):
    (SHOTS / f"{name}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))


def check(name, ok, note=""):
    results[name] = bool(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {note}", flush=True)
    if not ok:
        shot("fail-" + re.sub(r"\W+", "-", name))


def home():
    adb("shell", "am", "force-stop", APP)
    adb("logcat", "-c")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/uz.neocoder.mobix_client.MainActivity")
    return tap_ready("Take a photo")


def tap_ready(text, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        if any(text in t for t, _, _ in screen()):
            return True
        time.sleep(0.5)
    return False


adb("shell", "settings", "put", "global", "window_animation_scale", "0")
adb("shell", "cmd", "location", "set-location-enabled", "true")
adb("emu", "geo", "fix", "69.2797", "41.3111")
Path("hello.txt").write_text("hello")
adb("push", "hello.txt", "/sdcard/Download/hello.txt")
Path("hello.txt").unlink()

# mobix build apk --install, without the build
cli._install([V1], cli._phone_to_install_on(None, late=True)[0])
check("the app opens after --install", tap_ready("Take a photo"))
shot("1-home")

# location
tap("I am here")
asked = tap("While using the app", "WHILE USING THE APP", seconds=15)
adb("emu", "geo", "fix", "69.2797", "41.3111")
got = said(r"location (\S+ \S+)", 40)
check("location, after Android asked", asked and got, got)
shot("2-location")

# file
tap("Choose a file")
time.sleep(2)
if not tap("hello.txt", seconds=6):
    tap("Show roots", seconds=4)
    tap("Downloads", seconds=4)
    tap("hello.txt", seconds=10)
check("a picked file", said(r"file (hello\.txt 5)"))

# camera: the emulator's camera app asks its own first questions
tap_ready("Take a photo")
tap("Take a photo")
got = None
for turn in range(14):
    got = said(r"photo (photo\.jpg \d+)", 0)
    if got:
        break
    if not tap("While using the app", "Only this time", "Allow", "NEXT", "Next", "Got it", "OK", "Done",
               "com.android.camera2:id/done_button", seconds=1):
        if turn % 3 == 2 or turn > 8:
            tap("Shutter", "com.android.camera2:id/shutter_button", seconds=2)
    time.sleep(1.5)
check("a photo from the camera app", got, got)
time.sleep(3)
tap_ready("Take a photo")
shot("3-photo")
if got:
    n = int(got.split()[1])
    check("the photo is made smaller", 5_000 < n < 3_000_000, n)

# notifications: asked, planned, shown while the app is gone, opens its screen
tap("Remind me")
tap("Allow", seconds=10)
time.sleep(1)
adb("shell", "input", "keyevent", "KEYCODE_HOME")
time.sleep(1)
adb("shell", "am", "kill", APP)
alive = adb("shell", "pidof", APP).strip()
shown = False
for _ in range(90):
    if "Time to go out" in adb("shell", "dumpsys", "notification", "--noredact"):
        shown = True
        break
    time.sleep(1)
check("a notification while the app is closed", shown, f"(process {'alive' if alive else 'gone'})")
adb("logcat", "-c")
adb("shell", "cmd", "statusbar", "expand-notifications")
time.sleep(2)
shot("4-notification")
tap("Time to go out", seconds=10)
check("a tap on it opens its screen", said(r"(reminder opened)", 40))
time.sleep(2)
shot("5-reminder")

# web page and video
home()
tap("Web page")
got = said(r"web (loaded \S+|error .*)", 40)
check("a web page", got and got.startswith("loaded"), got)
time.sleep(2)
shot("6-web")
adb("shell", "input", "keyevent", "KEYCODE_BACK")
tap_ready("Take a photo")
tap("Video")
got = said(r"video (ready \S+|error .*)", 30)
check("a video opens", got and got.startswith("ready"), got)
tap("Play")
time.sleep(1.5)
shot("7-video")
check("a video plays to its end", said(r"(video end)", 20) and not said(r"video error (.*)", 0))
shot("8-video-end")

# the update: Place.title is called Place.name now
before = [t for t, _, _ in screen()]
home()
before = [t for t, _, _ in screen() if "Place " in t]
subprocess.run(["adb", "install", "-r", str(V2)], check=True, stdout=subprocess.DEVNULL)
opened = home()
time.sleep(2)
after = [t for t, _, _ in screen() if "Place " in t]
shot("9-after-update")
check("an update with a renamed field keeps the data", opened and before and after == before, f"{before} -> {after}")

trouble = said(r"(Traceback.*|\w+Error: .*)", 0)
crash = [line for line in adb("logcat", "-d", "-b", "crash").splitlines() if APP in line]
check("no crash", not trouble and not crash, trouble or crash[:3])
print(f"\n{sum(results.values())} of {len(results)} passed")
if not all(results.values()):
    print(adb("logcat", "-d", "-t", "300", "python.stdout", "python.stderr", "mobix", "AndroidRuntime:E", "flutter", "*:S"))
    sys.exit(1)
