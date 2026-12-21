"""Measures how long an APK takes to show its first real screen, on a running emulator.

For each run: force-stop the app, start a screen recording, launch the app, then read the video.
Start = first frame that differs from the launcher; ready = first frame whose top part (title and
search box) matches the settled screen. Same method for every APK, so the numbers compare fairly.

    python measure_startup.py <apk> <tag> [runs]
"""
import base64
import io
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

PKG = "dev.mobix.shop"
FPS = 20


def adb(*args: str, check: bool = False) -> str:
    r = subprocess.run(["adb", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(r.stderr)
    return r.stdout


def diff(a: Image.Image, b: Image.Image) -> float:
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def one_run(work: Path, n: int) -> float | None:
    adb("shell", "am", "force-stop", PKG)
    time.sleep(3)
    adb("shell", "rm", "-f", "/sdcard/r.mp4")
    rec = subprocess.Popen(["adb", "shell", "screenrecord", "--time-limit", "18", "/sdcard/r.mp4"])
    time.sleep(1.5)
    adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1")
    rec.wait()
    time.sleep(1)
    video = work / f"run{n}.mp4"
    adb("pull", "/sdcard/r.mp4", str(video))
    frames = work / f"frames{n}"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"fps={FPS},scale=270:-1",
                    str(frames / "%04d.png")], check=True)
    files = sorted(frames.glob("*.png"))
    # Small and blurred, so the video encoder's noise does not count as a change.
    imgs = [Image.open(f).convert("L").resize((90, 200)).filter(ImageFilter.GaussianBlur(1)) for f in files]
    if len(imgs) < 10:
        return None
    top = (0, 12, 90, 44)            # title and search box, below the status bar
    first, last = imgs[0], imgs[-1].crop(top)
    from_launcher = [round(diff(im, first), 1) for im in imgs]
    to_ready = [round(diff(im.crop(top), last), 1) for im in imgs]
    print(f"  run {n} change-from-launcher:", from_launcher[::2])
    print(f"  run {n} distance-to-ready:   ", to_ready[::2])
    start = next((i for i, d in enumerate(from_launcher) if d > 4), None)
    if start is None:
        return None
    ready = next((i for i in range(start, len(imgs)) if to_ready[i] < 10), None)
    if ready is None:
        return None
    return (ready - start) / FPS


def main() -> None:
    apk, tag = sys.argv[1], sys.argv[2]
    runs = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    work = Path("measure") / tag
    work.mkdir(parents=True, exist_ok=True)
    adb("uninstall", PKG)
    adb("install", "-r", apk, check=True)
    adb("logcat", "-c")
    times = [one_run(work, n) for n in range(runs)]
    time.sleep(2)
    shot = work / "home.png"
    shot.write_bytes(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True).stdout)
    mem = adb("shell", "dumpsys", "meminfo", PKG)
    pss = next((line.split()[2] for line in mem.splitlines() if "TOTAL PSS:" in line), "?")
    du = adb("shell", "du", "-sk", f"/data/data/{PKG}") or "?"
    log = adb("logcat", "-d", "-v", "time")
    marks = [line for line in log.splitlines()
             if "mobix" in line and ("first screen drawn" in line or "python" in line or "page sent" in line) or "Start proc" in line and PKG in line or "Displayed " + PKG in line]
    print("\n".join(marks[-30:]))
    warm = [t for t in times[1:] if t is not None]
    result = {"tag": tag, "apk_bytes": Path(apk).stat().st_size, "first_launch_s": times[0],
              "launches_s": times[1:], "median_s": statistics.median(warm) if warm else None,
              "pss_kb": pss, "data_kb": du.split()[0] if du.strip() else "?"}
    print("RESULT", json.dumps(result))
    im = Image.open(shot).convert("RGB")
    im.thumbnail((360, 800))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=72)
    print("SHOT", f"{tag}-home", base64.b64encode(buf.getvalue()).decode())
    adb("shell", "am", "force-stop", PKG)


if __name__ == "__main__":
    main()
