"""`mobix build apk --native`: the APK with Mobix's own client and CPython's official Android build.

No Flet and no third-party packager: the Flutter client (mobix/client/) draws the app,
and the Python that runs it is the Android build from python.org (PEP 738),
started by a small C bridge (mobix/client/android/app/src/main/cpp/mobixpy.c).

    build/mobix-native/            kept between builds (Gradle reuses its work)
      client/                      a copy of Mobix's Flutter client
        android/app/src/main/jniLibs/<abi>/libpython3.x.so ...
        android/app/src/main/assets/mobix/python.zip   the standard library
        android/app/src/main/assets/mobix/app.zip      your project + Mobix + packages

Python's official Android builds exist for arm64-v8a (phones) and x86_64
(emulators); there is none for old 32-bit phones (armeabi-v7a).

Fast rebuilds: the Flutter part of an APK (the client, Python, the manifest) only changes when
Mobix, the app's id/name/version or the CPU types change. Everything else is your Python code
in assets/mobix/app.zip. So after one full build the APK is kept in build/mobix-native/shell/,
and the next `mobix build apk` swaps app.zip inside it and signs it again: seconds, not minutes.
`mobix build apk --clean` always does the full build.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any

from ._download import DownloadError, fetch, fetch_archive, replace, rmtree
from ._elf import strip as strip_symbols
from .build import EXCLUDE, BuildError, _ignore
from .conf import settings

PYTHON_VERSION = os.environ.get("MOBIX_ANDROID_PYTHON", "3.14.11")
ABIS = {"arm64-v8a": ("aarch64", "android-arm64"), "x86_64": ("x86_64", "android-x64")}

# Parts of the standard library an app never uses on a phone.
STDLIB_SKIP = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data", "venv",
               "__pycache__", "site-packages", "turtle.py", "pydoc.py", "doctest.py", "__phello__",
               "_pyrepl", "tomllib/_tests"}


def client_source() -> Path:
    here = Path(__file__).resolve().parent
    for candidate in (here / "client",):
        if (candidate / "pubspec.yaml").exists():
            return candidate
    raise BuildError("Mobix's Flutter client sources were not found (mobix/client/).")


def android_python(abi: str) -> Path:
    """CPython's Android build for one CPU type, downloaded once to ~/.mobix/python-android."""
    triple = ABIS[abi][0]
    dest = Path.home() / ".mobix" / "python-android" / f"{PYTHON_VERSION}-{triple}"
    if (dest / ".done").exists():
        return dest
    name = f"python-{PYTHON_VERSION}-{triple}-linux-android.tar.gz"
    url = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{name}"
    print(f"  Downloading Python {PYTHON_VERSION} for Android ({abi}), once…", flush=True)
    archive = fetch_archive(url, dest.with_name(dest.name + ".tar.gz"), f"Python {PYTHON_VERSION} for Android ({abi})")
    rmtree(dest)
    dest.mkdir(parents=True)
    with tarfile.open(archive) as tar:
        tar.extractall(dest, filter="data")
    archive.unlink(missing_ok=True)
    (dest / ".done").write_text(url)
    return dest


def _prefix(root: Path) -> Path:
    """The folder that holds lib/libpython3.x.so inside the downloaded package."""
    for lib in root.rglob("libpython3*.so"):
        if lib.parent.name == "lib":
            return lib.parent.parent
    raise BuildError(f"No libpython3.x.so in {root}")


# CPython's own test modules, compiled; an app never imports them.
DYNLOAD_SKIP = ("_test", "_ctypes_test", "xxlimited", "xxsubtype", "_xxtestfuzz")


def _skip(rel: Path) -> bool:
    parts = rel.parts
    if parts and parts[0].startswith("config-3"):  # headers and scripts for building C extensions
        return True
    if len(parts) == 2 and parts[0] == "lib-dynload" and parts[1].startswith(DYNLOAD_SKIP):
        return True
    return any(p in STDLIB_SKIP for p in parts) or "/".join(parts[:2]) in STDLIB_SKIP or rel.suffix in (".pyc", ".a")


def _native_libs(lib: Path) -> list[Path]:
    """The .so files the app loads: Python's own copies (lib*_python.so) of OpenSSL and SQLite,
    not the plain-named duplicates, and not libpython3.so (the stable-ABI stub nothing here links to)."""
    names = {so.name for so in lib.glob("*.so")}
    keep = []
    for so in sorted(lib.glob("*.so")):
        if so.name == "libpython3.so" or so.name.replace(".so", "_python.so") in names:
            continue
        keep.append(so)
    return keep


def stage_python(client: Path, abi: str) -> None:
    prefix = _prefix(android_python(abi))
    jni = client / "android" / "app" / "src" / "main" / "jniLibs" / abi
    if jni.exists():
        shutil.rmtree(jni)
    jni.mkdir(parents=True)
    for so in _native_libs(prefix / "lib"):
        shutil.copy2(so, jni / so.name)
    inc = client / "android" / "app" / "src" / "main" / "python" / abi / "include"
    if inc.exists():
        shutil.rmtree(inc)
    shutil.copytree(prefix / "include", inc)
    assets = client / "android" / "app" / "src" / "main" / "assets" / "mobix"
    assets.mkdir(parents=True, exist_ok=True)
    stdlib = next(p for p in (prefix / "lib").iterdir() if p.is_dir() and p.name.startswith("python3"))
    with zipfile.ZipFile(assets / "python.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(stdlib.rglob("*")):
            rel = f.relative_to(stdlib)
            if f.is_file() and not _skip(rel):
                z.write(f, f"lib/{stdlib.name}/{rel.as_posix()}")


def _zip_tree(z: zipfile.ZipFile, src: Path, arc: str, skip: set[str] | None = None) -> None:
    for f in sorted(src.rglob("*")):
        rel = f.relative_to(src)
        if any(part in EXCLUDE or part in (skip or ()) for part in rel.parts):
            continue
        if f.is_file() and not f.name.endswith((".pyc", ".jks", ".keystore", ".before-migrate")) \
                and not f.name.startswith("db.sqlite3") and f.name not in ("mobix-schema.json", "google-services.json"):
            z.write(f, f"{arc}/{rel.as_posix()}" if arc else rel.as_posix())


def install_packages(work: Path, deps: list[str]) -> None:
    """pip install the app's packages into ``work``, only when the list changed since the last build."""
    stamp = work / ".mobix-packages"
    want = json.dumps({"deps": deps, "python": sys.version_info[:2]})
    if stamp.exists() and stamp.read_text() == want:
        return
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    if deps:
        # Pure-Python packages work as they are; packages with C code need an Android wheel.
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(work),
                                 "--no-compile", *deps], capture_output=True, text=True)
        if result.returncode != 0:
            raise BuildError("Installing the app's packages failed:\n" + result.stderr[-2000:])
        for bad in list(work.rglob("*.so")) + list(work.rglob("*.pyd")):
            print(f"  ! {bad.name} is compiled for this computer, not for Android: it will not load on the phone.")
    stamp.write_text(want)


def stage_app(project: Path, client: Path, out: Path | None = None) -> None:
    """The project, Mobix itself and the project's packages, as assets/mobix/app.zip (or ``out``)."""
    from . import theme
    from .scaffold import settings_module

    theme.font_map(str(project / "assets"))
    assets = client / "android" / "app" / "src" / "main" / "assets" / "mobix"
    assets.mkdir(parents=True, exist_ok=True)
    work = project / "build" / "mobix-native" / "packages"
    install_packages(work, ["certifi", *settings.REQUIREMENTS])
    runtime = Path(__file__).parent
    main = ('"""Written by mobix build: starts the app on the phone."""\nimport os\n\n'
            f'os.environ.setdefault("MOBIX_SETTINGS_MODULE", "{settings_module(project)}")\n\n'
            "import mobix\n\nmobix.run()\n")
    with zipfile.ZipFile(out or assets / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        _zip_tree(z, project, "")
        if not (project / "main.py").exists():
            z.writestr("main.py", main)
        _zip_tree(z, runtime, "mobix", skip={"templates", "client", "fonts", "contrib", "webadmin.py", "build.py"})
        _zip_tree(z, work, "site-packages", skip={".mobix-packages"})


# ----------------------------------------------------------------------------- permissions and icon

def app_icon(project: Path) -> Path | None:
    f = project / "assets" / "icon.png"
    return f if f.exists() else None


def _edge_color(png: bytes) -> str:
    """The average colour of the icon's top edge, for what Android shows around it; white when it can't be read."""
    import struct
    import zlib

    try:
        width, _, depth, kind, _, _, interlaced = struct.unpack(">IIBBBBB", png[16:29])
        size = {2: 3, 6: 4}.get(kind)
        if depth != 8 or size is None or interlaced:
            return "#FFFFFF"
        at, data = 8, b""
        while at < len(png):
            (n,) = struct.unpack(">I", png[at:at + 4])
            if png[at + 4:at + 8] == b"IDAT":
                data += png[at + 8:at + 8 + n]
            at += 12 + n
        row = bytearray(zlib.decompressobj().decompress(data, 1 + width * size))
        how, row = row[0], row[1:]
        if how in (1, 3, 4):           # filters that use the pixel on the left (there is no row above)
            for i in range(size, len(row)):
                row[i] = (row[i] + (row[i - size] // 2 if how == 3 else row[i - size])) & 255
        pixels = [row[i:i + size] for i in range(0, len(row), size)]
        solid = [p for p in pixels if size == 3 or p[3] > 200]
        if len(solid) < len(pixels) * 0.8:
            return "#FFFFFF"
        return "#" + "".join(f"{sum(p[c] for p in solid) // len(solid):02X}" for c in range(3))
    except (struct.error, zlib.error, IndexError, ValueError):
        return "#FFFFFF"


def stage_icon(project: Path, client: Path) -> None:
    """assets/icon.png becomes the app's icon: as it is on old phones, on a background in its own colour on
    Android 8 and newer, where the phone cuts icons into its own shape."""
    res = client / "android" / "app" / "src" / "main" / "res"
    adaptive = res / "mipmap-anydpi-v26" / "ic_launcher.xml"
    adaptive.unlink(missing_ok=True)
    icon = app_icon(project)
    if icon is None:
        return
    png = icon.read_bytes()
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        print("  ! assets/icon.png is not a PNG picture: the app gets Mobix's own icon.")
        return
    width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    if width != height or width < 192:
        print(f"  ! assets/icon.png is {width}×{height}: a square of 512×512 or more looks best.")
    for old in res.glob("mipmap-*/ic_launcher*.png"):
        old.unlink()
    for name in ("ic_launcher.png", "ic_launcher_app.png"):
        (res / "mipmap-xxxhdpi").mkdir(parents=True, exist_ok=True)
        (res / "mipmap-xxxhdpi" / name).write_bytes(png)
    adaptive.parent.mkdir(parents=True, exist_ok=True)
    adaptive.write_text('<?xml version="1.0" encoding="utf-8"?>\n'
                        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
                        f'    <background><color android:color="{_edge_color(png)}"/></background>\n'
                        '    <foreground><inset android:drawable="@mipmap/ic_launcher_app" android:inset="16.7%"/></foreground>\n'
                        '</adaptive-icon>\n', encoding="utf-8")


def stage_permissions(client: Path) -> None:
    """settings.ANDROID_PERMISSIONS, as the manifest of the release build (Gradle merges it into the main one)."""
    from .phone import android_permissions

    folder = client / "android" / "app" / "src" / "release"
    folder.mkdir(parents=True, exist_ok=True)
    rows = "".join(f'    <uses-permission android:name="{p}"/>\n' for p in _permissions_checked(android_permissions()))
    rows += PUSH_MANIFEST if settings.PUSH_URL else ""
    (folder / "AndroidManifest.xml").write_text(
        f'<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n{rows}</manifest>\n', encoding="utf-8")


def _permissions_checked(names: list[str]) -> list[str]:
    import re

    for p in names:
        if not re.fullmatch(r"[A-Za-z][\w.]*", p):
            raise BuildError(f"ANDROID_PERMISSIONS: {p!r} is not a permission's name.")
    return names


# ----------------------------------------------------------------------------- push notifications

# Firebase starts nothing by itself: the phone gets its address in push.register(), after the person agreed.
PUSH_MANIFEST = """    <application>
        <meta-data android:name="firebase_messaging_auto_init_enabled" android:value="false"/>
        <meta-data android:name="firebase_messaging_installation_id_enabled" android:value="true"/>
        <service android:name="uz.neocoder.mobix_client.PushService" android:exported="false">
            <intent-filter><action android:name="com.google.firebase.MESSAGING_EVENT"/></intent-filter>
        </service>
    </application>
"""


def push_values(project: Path) -> dict[str, str]:
    """What the Firebase library needs, from google-services.json. Empty when PUSH_URL is not set."""
    if not settings.PUSH_URL:
        return {}
    f = project / "google-services.json"
    if not f.exists():
        raise BuildError("PUSH_URL is set, but google-services.json is missing next to manage.py. Download it in the "
                         f"Firebase console (Project settings, your Android app {settings.APP_ID}), or empty PUSH_URL.")
    try:
        data = json.loads(f.read_text(encoding="utf-8-sig"))
        clients = {c["client_info"]["android_client_info"]["package_name"]: c for c in data["client"]
                   if "android_client_info" in c["client_info"]}
        if settings.APP_ID not in clients:
            raise BuildError(f"google-services.json is for {', '.join(clients) or 'no Android app'}, not for APP_ID "
                             f"{settings.APP_ID}. Add an Android app with that name in the Firebase console.")
        mine = clients[settings.APP_ID]
        return {"google_app_id": str(mine["client_info"]["mobilesdk_app_id"]),
                "google_api_key": str(mine["api_key"][0]["current_key"]),
                "gcm_defaultSenderId": str(data["project_info"]["project_number"]),
                "project_id": str(data["project_info"]["project_id"])}
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise BuildError(f"google-services.json can't be read ({type(exc).__name__}: {exc}). Download it again.") from exc


def server_keys(project: Path) -> list[str]:
    """Firebase's key for your server, left in the app's folder: whoever has the APK could send in your name."""
    found = []
    for f in project.rglob("*.json"):
        rel = f.relative_to(project)
        if not EXCLUDE.intersection(rel.parts) and f.stat().st_size < 20_000 \
                and '"private_key"' in f.read_text(encoding="utf-8", errors="ignore"):
            found.append(rel.as_posix())
    return sorted(found)


def stage_push(project: Path, client: Path) -> bool:
    """The values of google-services.json as Android resources. True: this app gets the Firebase library."""
    from xml.sax.saxutils import escape

    values = push_values(project)
    f = client / "android" / "app" / "src" / "main" / "res" / "values" / "mobix_push.xml"
    f.unlink(missing_ok=True)
    if values:
        f.parent.mkdir(parents=True, exist_ok=True)
        rows = "".join(f'    <string name="{k}" translatable="false">{escape(v)}</string>\n' for k, v in values.items())
        f.write_text(f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n{rows}</resources>\n', encoding="utf-8")
    return bool(values)


# ----------------------------------------------------------------------------- the C bridge

BRIDGE_URL = "https://github.com/xudikk/mobix/releases/download/v{version}/libmobixpy-py{py}-{abi}.so"


def prebuilt_bridge(abi: str) -> Path | None:
    """libmobixpy.so built by Mobix's release for this CPU type, so this computer needs no NDK.

    Looked for in $MOBIX_BRIDGE_DIR/<abi>/, then ~/.mobix/bridge/, then downloaded once (a few KB)
    from the GitHub Release of this Mobix version. None: Gradle compiles it (and fetches the NDK).
    """
    from . import __version__

    py = ".".join(PYTHON_VERSION.split(".")[:2])
    own = os.environ.get("MOBIX_BRIDGE_DIR")
    if own:
        f = Path(own) / abi / "libmobixpy.so"
        return f if f.exists() else None
    dest = Path.home() / ".mobix" / "bridge" / f"{__version__}-py{py}" / abi / "libmobixpy.so"
    if dest.exists():
        return dest
    if os.environ.get("MOBIX_NO_DOWNLOAD") == "1":
        return None
    url = BRIDGE_URL.format(version=__version__, py=py, abi=abi)
    part = dest.with_suffix(".download")
    try:
        fetch(url, part, f"Mobix's Python bridge ({abi})", tries=4, timeout=30, quiet=True)
    except DownloadError as e:
        if "the server answered 4" in str(e):   # an unreleased Mobix: Gradle builds the bridge itself
            return None
        raise BuildError(str(e)) from e   # a bad connection: not a reason to download the 1 GB NDK instead
    if part.read_bytes()[:4] != b"\x7fELF":
        part.unlink(missing_ok=True)
        return None
    replace(part, dest)
    return dest


# ------------------------------------------------------------------------- fast rebuilds

def _tree_files(root: Path) -> dict[str, str]:
    """path -> sha1 of each file of Mobix's Flutter client (what decides the Flutter part of the APK)."""
    skip = {"build", ".dart_tool", ".gradle", "jniLibs", "assets", "python", "ephemeral", ".cxx"}
    out = {}
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if f.is_file() and not skip.intersection(rel.parts) and not f.name.startswith(".flutter-plugins"):
            out[rel.as_posix()] = hashlib.sha1(f.read_bytes()).hexdigest()
    return out


def shell_parts(archs: list[str], universal: bool) -> dict[str, Any]:
    """Everything that ends up in the APK except your Python code. Same parts: the Flutter build can be reused."""
    from . import __version__
    from .phone import android_permissions
    from .toolchain import FLUTTER_VERSION

    project = Path(os.environ.get("MOBIX_PROJECT_DIR") or os.getcwd())
    icon = app_icon(project)
    push = push_values(project)
    return {"mobix": __version__, "client": _tree_files(client_source()), "flutter": FLUTTER_VERSION,
            "python": PYTHON_VERSION, "stdlib_skip": sorted(STDLIB_SKIP), "archs": archs, "universal": universal,
            "id": settings.APP_ID, "name": settings.APP_NAME, "version": str(settings.VERSION),
            "build": int(settings.BUILD_NUMBER), "format": 4, "permissions": android_permissions(),
            "icon": hashlib.sha1(icon.read_bytes()).hexdigest() if icon else "",
            "push": hashlib.sha1(json.dumps(push).encode()).hexdigest() if push else ""}


def shell_key(archs: list[str], universal: bool) -> str:
    return hashlib.sha256(json.dumps(shell_parts(archs, universal), sort_keys=True).encode()).hexdigest()


def _why_full(old: dict[str, Any], new: dict[str, Any]) -> str:
    """In a few words, what changed since the kept build (printed before a full build)."""
    if not old:
        return "the first build of this project"
    changed = [k for k in new if k != "client" and old.get(k) != new[k]]
    a, b = old.get("client") or {}, new["client"]
    files = sorted(f for f in set(a) | set(b) if a.get(f) != b.get(f))
    if files:
        changed.append("Mobix's client (" + ", ".join(files[:3]) + ("…" if len(files) > 3 else "") + ")")
    return ", ".join(changed) + " changed" if changed else "the kept APK is missing"


def _build_tools(env: dict[str, str]) -> tuple[Path, Path] | None:
    """zipalign and apksigner from the Android SDK's build tools (the newest installed)."""
    sdk = env.get("ANDROID_HOME")
    if not sdk:
        return None
    win = os.name == "nt"
    for d in sorted((Path(sdk) / "build-tools").glob("*"), reverse=True):
        za, signer = d / ("zipalign.exe" if win else "zipalign"), d / ("apksigner.bat" if win else "apksigner")
        if za.exists() and signer.exists():
            return za, signer
    return None


def debug_keystore(env: dict[str, str]) -> Path | None:
    """Android's debug key (the one Android Studio uses), made with keytool if this computer has none.

    APKs without an upload key are signed with it, by Gradle and by the fast rebuild alike, so a
    rebuilt APK installs over the last one.
    """
    homes = [env.get("ANDROID_USER_HOME"), env.get("ANDROID_SDK_HOME") and str(Path(env["ANDROID_SDK_HOME"]) / ".android"),
             str(Path.home() / ".android")]
    for home in filter(None, homes):
        ks = Path(home) / "debug.keystore"
        if ks.exists():
            return ks
    java = env.get("JAVA_HOME")
    keytool = (Path(java) / "bin" / ("keytool.exe" if os.name == "nt" else "keytool")) if java else None
    tool = str(keytool) if keytool and keytool.exists() else shutil.which("keytool")
    if not tool:
        return None
    ks = Path(next(filter(None, homes))) / "debug.keystore"
    ks.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([tool, "-genkeypair", "-v", "-keystore", str(ks), "-storepass", "android", "-alias",
                        "androiddebugkey", "-keypass", "android", "-keyalg", "RSA", "-keysize", "2048", "-validity",
                        "10000", "-dname", "CN=Android Debug,O=Android,C=US"], env=env, capture_output=True, text=True)
    return ks if r.returncode == 0 and ks.exists() else None


SIGNATURE_FILES = (".SF", ".RSA", ".DSA", ".EC")


def repack(shell: Path, app_zip: Path | None, out: Path, tools: tuple[Path, Path], env: dict[str, str],
           signing: dict[str, str]) -> None:
    """``shell`` with assets/mobix/app.zip replaced, aligned and signed again, written to ``out``.

    Debug symbols are taken out of the .so files on the way (Flutter's engine: 165 MB to 12 MB).
    Without ``app_zip`` the app stays as it is: the first build comes here for the symbols alone.

    ``signing``: keystore and alias; the password is in env["MOBIX_SIGN_PASSWORD"].
    """
    zipalign, apksigner = tools
    tmp = out.with_name(out.name + ".unaligned")
    aligned = out.with_name(out.name + ".aligned")
    new = app_zip.read_bytes() if app_zip else None
    with zipfile.ZipFile(shell) as zin, zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            name = info.filename
            if name.startswith("META-INF/") and (name.endswith(SIGNATURE_FILES) or name == "META-INF/MANIFEST.MF"):
                continue   # the old signature: apksigner writes a new one
            item = zipfile.ZipInfo(name, date_time=info.date_time)
            item.compress_type = info.compress_type
            item.external_attr = info.external_attr
            data = new if new is not None and name == "assets/mobix/app.zip" else zin.read(info)
            zout.writestr(item, strip_symbols(data) if name.startswith("lib/") and name.endswith(".so") else data)
    run = lambda cmd: subprocess.run([str(c) for c in cmd], env=env, capture_output=True, text=True)  # noqa: E731
    r = run([zipalign, "-P", "16", "-f", "4", tmp, aligned])
    if r.returncode != 0:   # build tools older than 35 have no -P (16 KB pages)
        r = run([zipalign, "-f", "4", tmp, aligned])
    tmp.unlink(missing_ok=True)
    if r.returncode != 0:
        raise BuildError("zipalign failed:\n" + (r.stderr or r.stdout)[-1500:])
    cmd = [apksigner, "sign", "--ks", signing["keystore"], "--ks-key-alias", signing["alias"],
           "--ks-pass", "env:MOBIX_SIGN_PASSWORD", "--key-pass", "env:MOBIX_SIGN_PASSWORD"]
    r = run([*cmd, "--out", out, aligned])
    aligned.unlink(missing_ok=True)
    if r.returncode != 0:
        raise BuildError("apksigner failed:\n" + (r.stderr or r.stdout)[-1500:])
    Path(str(out) + ".idsig").unlink(missing_ok=True)   # v4 signature file, only for `adb install --incremental`


def _print_outputs(project: Path, files: list[Path], started: float) -> None:
    import time

    for f in files:
        print(f"  ✔ {f.relative_to(project)}  ({f.stat().st_size / 1_000_000:.1f} MB)")
    minutes, seconds = divmod(int(time.monotonic() - started), 60)
    print(f"  Built in {minutes} min {seconds} s." if minutes else f"  Built in {seconds} s.")


# What a build prints when the cause is the connection, or a file another program held for a moment:
# running the same build again usually works, so Mobix does that itself.
NETWORK = ("Could not GET", "Could not HEAD", "Could not download", "Could not resolve", "Too Many Requests",
           "downloading artifacts from the network", "Connection reset", "Connection refused", "Connection timed out",
           "Read timed out", "connect timed out", "timed out", "SocketException", "SocketTimeoutException",
           "UnknownHostException", "SSLHandshakeException", "Remote host terminated the handshake", "Premature EOF",
           "Premature end of Content-Length", "Failed host lookup", "Got socket error", "ClientException",
           "Error reading Zip content", "zip END header not found", "Failed to download")
LOCKED = ("being used by another process", "The process cannot access the file", "Unable to delete directory",
          "AccessDeniedException", "Timeout waiting to lock", "Failed to create parent directory")
MEMORY = ("insufficient memory for the Java Runtime", "Could not reserve enough space", "daemon disappeared unexpectedly",
          "java.lang.OutOfMemoryError", "Unable to start the daemon process")


def why_failed(output: str) -> str:
    """'network', 'locked', 'memory', or '' when the build failed for a reason of its own."""
    for kind, signs in (("memory", MEMORY), ("network", NETWORK), ("locked", LOCKED)):
        if any(s in output for s in signs):
            return kind
    return ""


def _run_logged(cmd: list[str], cwd: Path, env: dict[str, str], log: Path) -> tuple[int, str]:
    """Run a command, showing its output as it comes and keeping it in ``log``."""
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    text = []
    assert proc.stdout is not None
    with open(log, "ab") as f:
        for raw in proc.stdout:
            f.write(raw)
            line = raw.decode("utf-8", "replace")
            text.append(line)
            print("    " + line.rstrip(), flush=True)
    return proc.wait(), "".join(text)


def _drop_broken_gradle(output: str, env: dict[str, str]) -> None:
    """A half-downloaded Gradle stays in the wrapper's folder and fails every build after it: remove it."""
    if "zip END header not found" not in output and "GradleWrapperMain" not in output:
        return
    home = Path(env.get("GRADLE_USER_HOME") or Path.home() / ".gradle")
    for d in (home / "wrapper" / "dists").glob("*/*"):
        if not any(f.suffix == ".ok" for f in d.glob("*")):    # .ok: the wrapper unpacked this one completely
            rmtree(d)


def run_flutter(cmd: list[str], cwd: Path, env: dict[str, str], log: Path, tries: int = 3) -> None:
    """``flutter build``, tried again by itself when the connection or a locked file broke it."""
    import time

    log.unlink(missing_ok=True)
    env = dict(env)
    for attempt in range(1, tries + 1):
        code, output = _run_logged(cmd, cwd, env, log)
        if code == 0:
            return
        kind = why_failed(output)
        if not kind or attempt == tries:
            break
        _drop_broken_gradle(output, env)
        if kind == "memory":     # Gradle asks for 4 GB; a computer with many programs open may not have it
            env["GRADLE_OPTS"] = (env.get("GRADLE_OPTS", "") + " -Dorg.gradle.jvmargs=-Xmx1536m").strip()
        what = {"network": "the connection broke while Gradle was downloading",
                "locked": "another program (an antivirus, most often) held one of the files",
                "memory": "there was not enough free memory, so Gradle gets less this time"}[kind]
        print(f"\n  ! The build stopped: {what}.\n    Nothing is lost, continuing by itself "
              f"({attempt + 1} of {tries}) …\n", flush=True)
        time.sleep({"network": 8, "locked": 4, "memory": 2}[kind] * attempt)
    hint = {"network": "The internet connection kept breaking. What was downloaded is kept: run the same command again.",
            "locked": "A file stayed locked by another program. Close what uses the project's build folder and run it again.",
            "memory": "Not enough free memory for Gradle. Close some programs and run it again."}.get(
                kind, "'mobix doctor' checks your setup.")
    raise BuildError(f"The Flutter build failed. {hint}\n    The whole output is in {log}")


def build_native(project: Path, target: str = "apk", archs: list[str] | None = None,
                 clean: bool = False, sign: bool = True, universal: bool = False) -> list[Path]:
    """Build an APK (to install) or an AAB (for Google Play) with Mobix's own client."""
    import time

    from .build import ask_password, signing_config

    started = time.monotonic()
    if target not in ("apk", "aab"):
        raise BuildError(f"Unknown target '{target}'. Use 'apk' or 'aab'.")
    push_values(project)            # says what is missing before anything is downloaded
    keys = server_keys(project)
    if keys:
        raise BuildError(f"{', '.join(keys)} is a private key for your server. Everything in an APK can be read: move it "
                         "out of the app's folder.")
    wanted = archs or ["arm64-v8a"]
    if "armeabi-v7a" in wanted:
        print("  armeabi-v7a (old 32-bit phones) is left out: Python's official Android build has no 32-bit ARM.")
    archs = [a for a in wanted if a in ABIS]
    if not archs:
        raise BuildError("Python's Android build exists for arm64-v8a and x86_64 only.")
    from .toolchain import ToolchainError, ensure

    # The NDK (more than 1 GB) is needed only to compile the bridge, or to strip an AAB for Google Play.
    bridges = {abi: prebuilt_bridge(abi) for abi in archs}
    prebuilt = all(bridges.values())
    need_ndk = target == "aab" or not prebuilt
    try:
        flutter, tool_env = ensure(ndk=need_ndk, meanwhile=[lambda abi=abi: android_python(abi) for abi in archs])
    except ToolchainError as e:
        raise BuildError(str(e)) from e
    stage = project / "build" / "mobix-native"
    client = stage / "client"
    if clean:
        rmtree(stage)
    env = dict(tool_env)
    cfg = signing_config(project) if sign else None
    if cfg:
        password = ask_password()
        env.update({"MOBIX_SIGN_STORE": cfg["keystore"], "MOBIX_SIGN_ALIAS": cfg["alias"],
                    "MOBIX_SIGN_PASSWORD": password})
        print(f"  Signing with {cfg['keystore']}")
    elif target == "aab":
        print("  No upload key yet: Google Play needs the AAB signed with your key. Run 'mobix sign' first.")
    else:
        print("  No upload key yet: the APK gets a debug signature (fine for testing on your phone).")
        print("  Run 'mobix sign' once to make a release key for Google Play.")
        debug = debug_keystore(env)
        if debug is not None:   # the same key for Gradle and for the fast rebuild
            cfg = {"keystore": str(debug), "alias": "androiddebugkey"}
            env.update({"MOBIX_SIGN_STORE": str(debug), "MOBIX_SIGN_ALIAS": "androiddebugkey",
                        "MOBIX_SIGN_PASSWORD": "android"})
    name = settings.APP_ID.split(".")[-1]
    dist = project / "dist"
    shells = stage / "shell"
    parts = shell_parts(archs, universal) if target == "apk" else {}
    tools = _build_tools(env) if target == "apk" else None
    signing = {"keystore": cfg["keystore"], "alias": cfg["alias"]} if cfg else None

    # ---- fast path: only the Python code changed since the last full build
    manifest = shells / "shells.json"
    info: dict[str, Any] = {}
    if manifest.exists():
        try:
            info = json.loads(manifest.read_text())
        except ValueError:
            info = {}
    if (target == "apk" and tools and signing and info
            and os.environ.get("MOBIX_FULL_BUILD") != "1"):
        if info.get("parts") == parts and all((shells / f).exists() for f in info["files"]):
            print(f"  Building {settings.APP_NAME} {settings.VERSION} (APK, {', '.join(archs)}): "
                  "only your Python code changed, the Flutter part is reused …")
            app_zip = stage / "app.zip"
            stage_app(project, client, out=app_zip)
            dist.mkdir(exist_ok=True)
            copied = []
            for f in info["files"]:
                dest = dist / f
                repack(shells / f, app_zip, dest, tools, env, signing)
                copied.append(dest)
            _print_outputs(project, copied, started)
            return copied

    # ---- full build
    if target == "apk":
        reason = ("MOBIX_FULL_BUILD=1" if os.environ.get("MOBIX_FULL_BUILD") == "1" else
                  "no build tools (zipalign, apksigner) found" if not tools else
                  "no key to sign with (keytool not found)" if not signing else
                  _why_full(info.get("parts") or {}, parts))
        print(f"  Full build: {reason}.")
    src = client_source()
    shutil.copytree(src, client, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("build", ".dart_tool", "jniLibs", "assets", "python"))
    stage_icon(project, client)
    stage_permissions(client)
    push = stage_push(project, client)
    for abi in archs:
        stage_python(client, abi)
        bridge = bridges[abi]
        if bridge is not None:
            shutil.copy2(bridge, client / "android" / "app" / "src" / "main" / "jniLibs" / abi / "libmobixpy.so")
    if not prebuilt:   # Gradle compiles the bridge: the NDK and CMake are downloaded on the first build
        for abi in archs:
            (client / "android" / "app" / "src" / "main" / "jniLibs" / abi / "libmobixpy.so").unlink(missing_ok=True)
    stage_app(project, client)
    platforms = ",".join(ABIS[a][1] for a in archs)
    cmd = [flutter, "build", target, "--release", "--no-tree-shake-icons", "--target-platform", platforms,
           "--build-name", str(settings.VERSION), "--build-number", str(int(settings.BUILD_NUMBER)),
           "--android-project-arg", f"mobixAppId={settings.APP_ID}",
           "--android-project-arg", f"mobixAppName={settings.APP_NAME}",
           "--android-project-arg", f"mobixPush={'true' if push else 'false'}",
           "--android-project-arg", f"mobixPrebuiltBridge={'true' if prebuilt else 'false'}",
           "--android-project-arg", f"mobixNoNdk={'false' if need_ndk or not (tools and signing) else 'true'}"]
    if target == "apk" and len(archs) > 1 and not universal:
        cmd.append("--split-per-abi")
    print(f"  Building {settings.APP_NAME} {settings.VERSION} ({target.upper()}, {', '.join(archs)}) …")
    run_flutter(cmd, client, env, stage / "build.log")
    out = client / "build" / "app" / "outputs"
    files = sorted((out / ("flutter-apk" if target == "apk" else "bundle")).rglob(f"*-release.{target}"))
    if target == "apk" and len(files) > 1:   # with --split-per-abi Flutter also leaves a universal app-release.apk
        files = [f for f in files if f.name != "app-release.apk"] or files
    if not files:
        raise BuildError(f"The build finished but no .{target} was found in {out}")
    dist.mkdir(exist_ok=True)
    copied = []
    for f in files:
        abi = next((a for a in ABIS if a in f.name), None)
        if target == "apk" and abi is None and len(archs) == 1:
            abi = archs[0]
        suffix = f"-{abi}" if target == "apk" and abi else ""
        dest = dist / f"{name}-{settings.VERSION}{suffix}.{target}"
        if target == "apk" and tools and signing:
            repack(f, None, dest, tools, env, signing)
        else:
            shutil.copy2(f, dest)
        copied.append(dest)
    if target == "apk":   # keep the Flutter part for the next build
        if shells.exists():
            shutil.rmtree(shells)
        shells.mkdir(parents=True)
        for f in copied:
            shutil.copy2(f, shells / f.name)
        manifest.write_text(json.dumps({"parts": parts, "files": [f.name for f in copied]}))
    _print_outputs(project, copied, started)
    return copied


__all__ = ["build_native", "client_source", "android_python", "prebuilt_bridge", "repack", "shell_key", "_ignore"]
