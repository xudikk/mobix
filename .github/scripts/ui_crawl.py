"""Press through a built Mobix APK in the emulator, like a person would, and fail on any Python error.

    python .github/scripts/ui_crawl.py [--taps 60] [--events 400] finance.apk=dev.mobix.finance chat.apk=dev.mobix.chat …

1. Installs and opens the app.
2. Reads the screen with uiautomator (Flutter shows its widgets to it), taps every element that
   can be tapped and that it has not tapped on that screen yet, presses Back now and then, and
   opens the app again if it left.
3. Then Android's monkey adds random taps, swipes and typing.
4. Reads Python's output (logcat: python.stderr) and the app's crashes. A traceback whose last
   line is not a "does not exist" (a deleted item opened again) or a crash fails the run.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


def adb(*args: str, check: bool = False, timeout: float = 60) -> str:
    try:
        r = subprocess.run(["adb", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"  (adb {' '.join(args[:3])} took more than {timeout:.0f} s)", flush=True)
        return ""
    if check and r.returncode != 0:
        raise SystemExit(f"adb {' '.join(args)} failed: {r.stderr}")
    return r.stdout


def foreground() -> str:
    out = adb("shell", "dumpsys", "window", "displays", timeout=20)
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([\w.]+)/", out) or re.search(r"mFocusedApp=.*? ([\w.]+)/", out)
    return m.group(1) if m else ""


def launch(package: str) -> None:
    adb("shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")


def screen(package: str) -> list[tuple[str, tuple[int, int]]]:
    """(label, centre) for each tappable element of the app on the screen now (not system dialogs)."""
    xml = adb("exec-out", "uiautomator", "dump", "/dev/tty", timeout=20)
    xml = xml[xml.find("<?xml"):xml.rfind(">") + 1] if "<?xml" in xml else ""
    if not xml:
        return []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    found = []
    for node in root.iter("node"):
        if node.get("clickable") != "true" and node.get("long-clickable") != "true":
            continue
        if node.get("package") != package:   # "System UI isn't responding" and other system windows
            continue
        b = re.findall(r"\d+", node.get("bounds", ""))
        if len(b) != 4:
            continue
        x1, y1, x2, y2 = map(int, b)
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue
        label = (node.get("content-desc") or node.get("text") or node.get("class", "")).strip()
        found.append((f"{label}@{x1 // 40},{y1 // 40}", ((x1 + x2) // 2, (y1 + y2) // 2)))
    return found


def crawl(package: str, taps: int) -> int:
    done: set[str] = set()
    pressed = 0
    idle = 0
    while pressed < taps and idle < 6:
        if foreground() != package:
            launch(package)
            time.sleep(3)
        items = screen(package)
        sig = hashlib.md5("|".join(sorted(k for k, _ in items)).encode()).hexdigest()[:8]
        todo = [(k, xy) for k, xy in items if f"{sig}:{k}" not in done]
        if not todo:
            idle += 1
            adb("shell", "input", "keyevent", "KEYCODE_BACK")
            time.sleep(1.5)
            continue
        idle = 0
        key, (x, y) = todo[0]
        done.add(f"{sig}:{key}")
        adb("shell", "input", "tap", str(x), str(y))
        pressed += 1
        print(f"  tap {pressed:3d}: {key}", flush=True)
        time.sleep(1.2)
    return pressed


def problems(package: str, log_file: str) -> list[str]:
    log = open(log_file, errors="replace").read().splitlines()
    block = []
    for line in log:
        if "python.stderr" in line or "AndroidRuntime" in line or "mobix" in line:
            block.append(line)
    text = "\n".join(block)
    found = []
    for m in re.finditer(r"Traceback \(most recent call last\):.*?(?=Traceback \(most recent call last\)|\Z)", text, re.S):
        tb = m.group(0)
        last = [ln for ln in tb.splitlines() if re.search(r"\b\w+(Error|Exception|DoesNotExist)\b", ln)]
        if last and "DoesNotExist" in last[-1]:
            continue   # an item deleted on purpose, then opened from the back stack: "Not found" is right
        found.append(tb[-1500:])
    for line in log:
        if ("FATAL EXCEPTION" in line or "Python could not start" in line or f"ANR in {package}" in line
                or (f"Process {package}" in line and "has died" in line)):
            found.append(line)
    return found


def settle() -> None:
    """A CI emulator is still starting Google's apps for a minute after it boots, and the first
    on-screen keyboard costs more than the device has to spare: wait for it to calm down, and turn
    the keyboards off (taps and monkey need none; the app's text fields still take focus)."""
    for _ in range(60):
        if adb("shell", "getprop", "sys.boot_completed", timeout=10).strip() == "1":
            break
        time.sleep(2)
    time.sleep(40)
    # "ime disable" does not stick on these images, so remove the keyboard apps for this user.
    for line in adb("shell", "pm", "list", "packages", timeout=30).splitlines():
        name = line.strip().removeprefix("package:")
        if "inputmethod" in name:
            print("  removing keyboard", name, adb("shell", "pm", "uninstall", "--user", "0", name, timeout=60).strip())
    print("  keyboard now:", adb("shell", "settings", "get", "secure", "default_input_method", timeout=20).strip())
    adb("shell", "am", "broadcast", "-a", "android.intent.action.CLOSE_SYSTEM_DIALOGS")


def run(apk: str, package: str, taps: int, events: int) -> list[str]:
    """Monkey first (it needs nothing from the screen), then the element-by-element taps.

    logcat is written to a file the whole time, so a device that stops answering adb later
    (uiautomator waits for an idle screen, which a running animation never gives) still leaves
    everything the app printed.
    """
    print(f"== {package}  ({apk})", flush=True)
    adb("wait-for-device", timeout=120)
    settle()
    adb("install", "-r", apk, check=True, timeout=180)
    adb("logcat", "-c")
    log_file = f"logcat-{package}.txt"
    stalled = None
    logcat = subprocess.Popen(["adb", "logcat", "-v", "brief"], stdout=open(log_file, "w"), stderr=subprocess.STDOUT)
    try:
        launch(package)
        time.sleep(12)   # the first launch unpacks Python
        out = adb("shell", "monkey", "-p", package, "-s", "7", "--throttle", "250", "--pct-syskeys", "0",
                  "--pct-appswitch", "0", "--pct-anyevent", "0", "--pct-trackball", "0",
                  "--ignore-security-exceptions", "-v", str(events), timeout=900)
        done = re.search(r"Events injected: (\d+)", out)
        print(f"  monkey: {done.group(1) if done else '?'} of {events} events", flush=True)
        stalled = None
        if done is None or int(done.group(1)) < events:
            stalled = f"monkey stopped early ({done.group(1) if done else 'no answer from the device'})"
            print(f"  ! {stalled}:\n" + out[-1500:], flush=True)
        pressed = crawl(package, taps)
        print(f"  {pressed} element taps", flush=True)
        time.sleep(3)
    finally:
        logcat.terminate()
    found = problems(package, log_file)
    if stalled:   # what the device was doing: the busiest log tags and the app's last lines
        import collections

        lines = open(log_file, errors="replace").read().splitlines()
        tags = collections.Counter(m.group(1) for ln in lines if (m := re.match(r"^\w/([^(]+)\(", ln)))
        print("  busiest tags: " + ", ".join(f"{t.strip()} {n}" for t, n in tags.most_common(12)), flush=True)
        mine = [ln for ln in lines if re.search(r"python\.std|mobix|flutter|ActivityManager|InputMethod|ANR|lowmemory|"
                                                  r"Choreographer|WindowManager", ln)]
        print("  last lines:\n    " + "\n    ".join(mine[-90:]), flush=True)
        found.append(stalled + ": the app or the emulator stopped answering; see the logcat artifact")
    lines = sum(1 for _ in open(log_file, errors="replace"))
    print(f"  {len(found)} problem(s); {lines} logcat lines read", flush=True)
    if not any(package in line or "python.std" in line for line in open(log_file, errors="replace")):
        found.append(f"nothing from {package} in logcat: the app may not have started")
    for f in found:
        print(f)
        print("-" * 60, flush=True)
    adb("uninstall", package, timeout=60)
    return found


def main() -> None:
    args = sys.argv[1:]
    taps, events = 60, 400
    if "--taps" in args:
        i = args.index("--taps")
        taps = int(args[i + 1])
        del args[i:i + 2]
    if "--events" in args:
        i = args.index("--events")
        events = int(args[i + 1])
        del args[i:i + 2]
    failed = []
    for pair in args:
        apk, package = pair.split("=")
        if run(apk, package, taps, events):
            failed.append(package)
    if failed:
        sys.exit(f"Python errors or crashes in: {', '.join(failed)}")
    print("All apps: no Python errors and no crashes.")


if __name__ == "__main__":
    main()
