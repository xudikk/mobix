"""The tools an Android build needs, found on this computer or downloaded once into your home folder.

    ~/flutter/<version>/     Flutter (Mobix's client is built with this exact version)
    ~/java/17/               Java (JDK 17), only if none is installed
    ~/Android/sdk/           Android SDK, only if none is installed

Everything is shared by all your Mobix projects. A tool you already have (ANDROID_HOME,
JAVA_HOME, Android Studio's SDK) is used as it is.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Callable

from ._download import fetch_archive, replace, rmtree

FLUTTER_VERSION = "3.47.9"   # 3.50 draws big gradients with a hard edge; keep 3.47 until that is fixed
CMDLINE_TOOLS = "13114758"
SDK_PACKAGES = ["platform-tools", "platforms;android-36", "build-tools;36.0.0"]
NDK_VERSION = "28.2.13676358"   # FlutterExtension.ndkVersion of FLUTTER_VERSION: Gradle strips Flutter's engine with it


class ToolchainError(Exception):
    pass


def _os() -> str:
    return {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")


def _arm() -> bool:
    return platform.machine().lower() in ("arm64", "aarch64")


def _download(url: str, dest: Path, label: str) -> Path:
    print(f"  Downloading {label} (once) …", flush=True)
    return fetch_archive(url, dest, label)


def _unpack(archive: Path, into: Path) -> None:
    into.mkdir(parents=True, exist_ok=True)
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                target = (into / info.filename).resolve()
                if not str(target).startswith(str(into.resolve())):
                    continue
                z.extract(info, into)
                mode = info.external_attr >> 16
                if mode & 0o111:
                    os.chmod(target, mode & 0o777)
    else:
        with tarfile.open(archive) as t:
            t.extractall(into, filter="tar") if hasattr(tarfile, "data_filter") else t.extractall(into)
    archive.unlink(missing_ok=True)


# ------------------------------------------------------------------ Flutter

def flutter_home() -> Path:
    return Path.home() / "flutter" / FLUTTER_VERSION


def find_flutter() -> Path | None:
    exe = "flutter.bat" if _os() == "windows" else "flutter"
    mine = flutter_home() / "bin" / exe
    if mine.exists():
        return mine
    found = shutil.which("flutter")
    if found and flutter_version(Path(found).resolve().parent.parent) == FLUTTER_VERSION:
        return Path(found)
    return None


def flutter_version(root: Path) -> str | None:
    """The version of the Flutter SDK in root, without running it."""
    import json

    info = root / "bin" / "cache" / "flutter.version.json"
    try:
        return json.loads(info.read_text())["frameworkVersion"]
    except (OSError, ValueError, KeyError):
        pass
    old = root / "version"
    return old.read_text().strip() if old.exists() else None


def install_flutter() -> Path:
    """Flutter, the smallest way: a shallow git clone of this one version (about 35 MB) plus the Dart SDK
    Flutter fetches on its first run (about 220 MB). The release archive is 1.6-1.9 GB, most of it
    Flutter's git history; it is used only when git is missing (Flutter itself needs git anyway)."""
    git = shutil.which("git")
    if git and os.environ.get("MOBIX_FLUTTER_ARCHIVE") != "1":
        home = flutter_home()
        tmp = home.parent / f".{FLUTTER_VERSION}-clone"
        rmtree(tmp)
        tmp.parent.mkdir(parents=True, exist_ok=True)
        print(f"  Downloading Flutter {FLUTTER_VERSION} (about 35 MB, then the Dart SDK about 220 MB) (once) …",
              flush=True)
        clone = [git, "-c", "advice.detachedHead=false", "-c", "core.longpaths=true", "clone", "--quiet", "--depth", "1",
                 "--branch", FLUTTER_VERSION, "https://github.com/flutter/flutter.git", str(tmp)]
        for attempt in range(1, 4):
            if subprocess.run(clone).returncode == 0:
                # a branch named "stable", so Flutter reports its channel instead of "[user-branch]"
                subprocess.run([git, "-C", str(tmp), "switch", "--quiet", "-c", "stable"], check=False)
                replace(tmp, home)
                return find_flutter() or home / "bin" / ("flutter.bat" if _os() == "windows" else "flutter")
            rmtree(tmp)
            if attempt < 3:
                print(f"  ! Downloading Flutter failed, trying again ({attempt + 1} of 3) …", flush=True)
                time.sleep(3 * attempt)
        print("  git clone failed, downloading Flutter's release archive instead.")
    return _install_flutter_archive()


def _install_flutter_archive() -> Path:
    base = "https://storage.googleapis.com/flutter_infra_release/releases/stable"
    name = {"linux": f"linux/flutter_linux_{FLUTTER_VERSION}-stable.tar.xz",
            "windows": f"windows/flutter_windows_{FLUTTER_VERSION}-stable.zip",
            "mac": f"macos/flutter_macos_{'arm64_' if _arm() else ''}{FLUTTER_VERSION}-stable.zip"}[_os()]
    home = flutter_home()
    tmp = home.parent / f".{FLUTTER_VERSION}-download"
    rmtree(tmp)
    archive = _download(f"{base}/{name}", tmp / Path(name).name, f"Flutter {FLUTTER_VERSION} (about 1.9 GB)")
    _unpack(archive, tmp)
    replace(tmp / "flutter", home)
    shutil.rmtree(tmp, ignore_errors=True)
    return find_flutter() or home / "bin" / "flutter"


# --------------------------------------------------------------------- Java

MIN_JAVA, MAX_JAVA = 17, 26      # what Gradle and the Android plugin of Mobix's client run on


def java_version(root: Path) -> int | None:
    """The major version of a JDK folder, from its ``release`` file (None: not known)."""
    try:
        text = (root / "release").read_text(encoding="utf-8", errors="ignore")
        numbers = text.split('JAVA_VERSION="', 1)[1].split('"', 1)[0].split(".")
        return int(numbers[1] if numbers[0] == "1" else numbers[0].split("+")[0].split("-")[0])
    except (OSError, IndexError, ValueError):
        return None


def _usable_jdk(root: Path) -> bool:
    exe = "java.exe" if _os() == "windows" else "java"
    if not (root / "bin" / exe).exists():
        return False
    version = java_version(root)
    return version is None or MIN_JAVA <= version <= MAX_JAVA


def find_jdk() -> Path | None:
    """JAVA_HOME if it is new enough for Gradle, then Mobix's own copy, then Android Studio's."""
    env = os.environ.get("JAVA_HOME")
    if env and _usable_jdk(Path(env)):
        return Path(env)
    home = Path.home() / "java"
    if home.exists():
        for d in sorted((d for d in home.iterdir() if not d.name.startswith(".")), reverse=True):
            for root in (d, d / "Contents" / "Home"):
                if _usable_jdk(root):
                    return root
    studio = {"mac": [Path("/Applications/Android Studio.app/Contents/jbr/Contents/Home")],
              "windows": [Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Android" / "Android Studio" / "jbr"],
              "linux": [Path.home() / "android-studio" / "jbr", Path("/opt/android-studio/jbr")]}[_os()]
    return next((s for s in studio if _usable_jdk(s)), None)


def install_jdk() -> Path:
    arch = "aarch64" if _arm() else "x64"
    url = f"https://api.adoptium.net/v3/binary/latest/17/ga/{_os()}/{arch}/jdk/hotspot/normal/eclipse"
    home = Path.home() / "java"
    ext = ".zip" if _os() == "windows" else ".tar.gz"
    tmp = home / ".download"     # unpacked here first: a half-unpacked Java must not be found next time
    rmtree(tmp)
    archive = _download(url, tmp / f"jdk17{ext}", "Java 17 (about 200 MB)")
    _unpack(archive, tmp)
    for d in [d for d in tmp.iterdir() if d.is_dir()]:
        replace(d, home / d.name)
    shutil.rmtree(tmp, ignore_errors=True)
    found = find_jdk()
    if not found:
        raise ToolchainError(f"Java was downloaded to {home} but no bin/java was found there.")
    return found


# -------------------------------------------------------------- Android SDK

def find_sdk() -> Path | None:
    candidates = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")]
    home = Path.home()
    candidates += {"windows": [home / "AppData" / "Local" / "Android" / "Sdk"],
                   "mac": [home / "Library" / "Android" / "sdk"], "linux": [home / "Android" / "Sdk"]}[_os()]
    candidates.append(home / "Android" / "sdk")
    for c in candidates:
        if c and ((Path(c) / "platform-tools").exists() or (Path(c) / "cmdline-tools").exists()):
            return Path(c)
    return None


def _sdkmanager(sdk: Path) -> Path:
    name = "sdkmanager.bat" if _os() == "windows" else "sdkmanager"
    for c in [sdk / "cmdline-tools" / "latest" / "bin" / name, *sorted((sdk / "cmdline-tools").glob(f"*/bin/{name}"))]:
        if c.exists():
            return c
    raise ToolchainError(f"No sdkmanager in {sdk / 'cmdline-tools'}")


def install_sdk(sdk: Path | None = None) -> Path:
    """Android's command-line tools (sdkmanager), into a new SDK folder or into the one you have."""
    sdk = sdk or Path.home() / "Android" / "sdk"
    os_name = {"windows": "win", "mac": "mac", "linux": "linux"}[_os()]
    url = f"https://dl.google.com/android/repository/commandlinetools-{os_name}-{CMDLINE_TOOLS}_latest.zip"
    tmp = sdk / ".cmdline-tools-download"
    rmtree(tmp)
    _unpack(_download(url, tmp / "tools.zip", "Android command-line tools (about 150 MB)"), tmp)
    dest = sdk / "cmdline-tools" / "latest"
    dest.parent.mkdir(parents=True, exist_ok=True)
    replace(tmp / "cmdline-tools", dest)
    shutil.rmtree(tmp, ignore_errors=True)
    return sdk


LICENSES = "android-sdk-license"


def _run_sdkmanager(manager: Path, sdk: Path, packages: list[str], env: dict[str, str], attempts: int = 3) -> bool:
    quiet = subprocess.DEVNULL if not sys.stdout.isatty() else None
    for attempt in range(1, attempts + 1):
        if subprocess.run([str(manager), f"--sdk_root={sdk}", *packages], env=env, stdout=quiet).returncode == 0:
            return True
        if attempt < attempts:
            print(f"  ! sdkmanager failed, trying again ({attempt + 1} of {attempts}) …", flush=True)
            time.sleep(3 * attempt)
    return False


def ensure_sdk_packages(sdk: Path, jdk: Path) -> None:
    """Platform tools, the Android platform and build tools. Android's licenses are yours to accept:
    sdkmanager shows them in this terminal the first time."""
    if ((sdk / "platforms" / "android-36").exists() and (sdk / "build-tools" / "36.0.0").exists()
            and (sdk / "licenses" / LICENSES).exists()):
        return
    env = tool_env(sdk, jdk)
    try:
        manager = _sdkmanager(sdk)
    except ToolchainError:   # an SDK from Android Studio or a game engine, without the command-line tools
        install_sdk(sdk)
        manager = _sdkmanager(sdk)
    if not (sdk / "licenses" / LICENSES).exists():
        if not sys.stdin.isatty():
            raise ToolchainError("Android's SDK licenses have not been accepted on this computer. "
                                 f"Run this once and answer the questions:\n    {manager} --licenses")
        print("  Android's SDK licenses come next: read them and answer y to accept (asked once).", flush=True)
        subprocess.run([str(manager), f"--sdk_root={sdk}", "--licenses"], env=env, check=False)
        if not (sdk / "licenses" / LICENSES).exists():
            raise ToolchainError("Android's SDK license was not accepted, and Android's tools can't be installed "
                                 "without it. Run the build again and answer y to each question if you agree.")
    if (sdk / "platforms" / "android-36").exists() and (sdk / "build-tools" / "36.0.0").exists():
        return
    print("  Installing Android platform and build tools (once) …", flush=True)
    if not _run_sdkmanager(manager, sdk, SDK_PACKAGES, env):
        raise ToolchainError("sdkmanager could not install the Android packages. Check the internet connection and "
                             f"run the build again, or run: {manager} " + " ".join(f'"{p}"' for p in SDK_PACKAGES))


def ensure_ndk(sdk: Path, jdk: Path, attempts: int = 3) -> None:
    """The NDK Flutter's build uses, installed by sdkmanager before Gradle runs.

    Gradle would fetch it by itself, but a download that breaks halfway (seen in CI: "Error reading
    Zip content") then fails the whole build. Here it is tried again, and a half-unpacked folder is
    removed first.
    """
    ndk = sdk / "ndk" / NDK_VERSION
    if (ndk / "source.properties").exists():
        return
    try:
        manager = str(_sdkmanager(sdk))
    except ToolchainError:
        return  # no sdkmanager: Gradle fetches it itself
    env = tool_env(sdk, jdk)
    for attempt in range(1, attempts + 1):
        rmtree(ndk)
        print(f"  Installing the Android NDK {NDK_VERSION} (once, several hundred MB)"
              + (f", try {attempt} of {attempts}" if attempt > 1 else "") + " …", flush=True)
        r = subprocess.run([manager, f"--sdk_root={sdk}", f"ndk;{NDK_VERSION}"], env=env,
                           stdout=subprocess.DEVNULL if not sys.stdout.isatty() else None)
        if r.returncode == 0 and (ndk / "source.properties").exists():
            return
    raise ToolchainError(f"The Android NDK could not be installed (tried {attempts} times). "
                         f"Check the connection and run the build again, or: {manager} \"ndk;{NDK_VERSION}\"")


# ------------------------------------------------------------------ together

def tool_env(sdk: Path | None, jdk: Path | None) -> dict[str, str]:
    env = dict(os.environ)
    if jdk:
        env["JAVA_HOME"] = str(jdk)
        env["PATH"] = str(jdk / "bin") + os.pathsep + env.get("PATH", "")
    if sdk:
        env["ANDROID_HOME"] = env["ANDROID_SDK_ROOT"] = str(sdk)
    return env


def warm_flutter(flutter: Path, env: dict[str, str]) -> None:
    """Flutter downloads its Dart SDK and Android engine files on its first run. Done here, where a
    broken download is tried again, instead of in the middle of the build."""
    root = flutter.resolve().parent.parent
    stamp = root / "bin" / "cache" / ".mobix-android"
    if stamp.exists():
        return
    last = ""
    for attempt in range(1, 4):
        r = subprocess.run([str(flutter), "precache", "--android", "--no-ios", "--no-web", "--no-linux", "--no-windows",
                            "--no-macos", "--no-fuchsia"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            stamp.parent.mkdir(parents=True, exist_ok=True)
            stamp.write_text(FLUTTER_VERSION)
            return
        last = (r.stderr or r.stdout)[-800:]
        if attempt < 3:
            print(f"  ! Flutter's first download failed, trying again ({attempt + 1} of 3) …", flush=True)
            time.sleep(3 * attempt)
    raise ToolchainError(f"Flutter could not download its own files (tried 3 times):\n{last}")


def ensure(ndk: bool = True, meanwhile: list[Callable[[], object]] | None = None) -> tuple[str, dict[str, str]]:
    """Flutter's command and the environment to run it in; downloads what is missing (once).

    Flutter and the ``meanwhile`` jobs (Python for Android) download side by side with Java and the
    Android SDK, so the first build waits for the slowest of them, not for their sum.
    """
    from concurrent.futures import ThreadPoolExecutor

    base = dict(os.environ)
    base.setdefault("FLUTTER_SUPPRESS_ANALYTICS", "true")

    def get_flutter() -> Path:
        path = find_flutter() or install_flutter()
        warm_flutter(path, base)
        return path

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [pool.submit(get_flutter), *(pool.submit(job) for job in meanwhile or [])]
            jdk = find_jdk() or install_jdk()
            sdk = find_sdk() or install_sdk()
            ensure_sdk_packages(sdk, jdk)
            if ndk:
                ensure_ndk(sdk, jdk)
            flutter = jobs[0].result()
            for job in jobs[1:]:
                job.result()
    except OSError as e:  # network, disk
        raise ToolchainError(f"Setting up the Android tools failed: {e}") from e
    env = tool_env(sdk, jdk)
    env.setdefault("FLUTTER_SUPPRESS_ANALYTICS", "true")
    return str(flutter), env


def report() -> list[tuple[str, Path | None, str]]:
    """What a build needs, where it is, and how big the one-time download is (for `mobix doctor`)."""
    flutter = find_flutter()
    return [(f"Flutter {FLUTTER_VERSION}", flutter.parent.parent if flutter else None, "about 300 MB"),
            ("Android SDK", find_sdk(), "about 1 GB"),
            ("Java (JDK 17)", find_jdk(), "about 200 MB")]
