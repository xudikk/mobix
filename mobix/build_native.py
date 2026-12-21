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
"""

from __future__ import annotations

import io
import os
import shutil
import ssl
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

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


def _ctx() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def android_python(abi: str) -> Path:
    """CPython's Android build for one CPU type, downloaded once to ~/.mobix/python-android."""
    triple = ABIS[abi][0]
    dest = Path.home() / ".mobix" / "python-android" / f"{PYTHON_VERSION}-{triple}"
    if (dest / ".done").exists():
        return dest
    name = f"python-{PYTHON_VERSION}-{triple}-linux-android.tar.gz"
    url = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{name}"
    print(f"  Downloading Python {PYTHON_VERSION} for Android ({abi}), once…", flush=True)
    with urllib.request.urlopen(url, timeout=300, context=_ctx()) as res:
        data = res.read()
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        tar.extractall(dest, filter="data")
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
        if f.is_file() and not f.name.endswith((".pyc", ".jks", ".keystore")) and not f.name.startswith("db.sqlite3"):
            z.write(f, f"{arc}/{rel.as_posix()}" if arc else rel.as_posix())


def stage_app(project: Path, client: Path) -> None:
    """The project, Mobix itself and the project's packages, as assets/mobix/app.zip."""
    from . import theme
    from .scaffold import settings_module

    theme.font_map(str(project / "assets"))
    assets = client / "android" / "app" / "src" / "main" / "assets" / "mobix"
    assets.mkdir(parents=True, exist_ok=True)
    work = project / "build" / "mobix-native" / "packages"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    deps = ["certifi", *settings.REQUIREMENTS]
    if deps:
        # Pure-Python packages work as they are; packages with C code need an Android wheel.
        result = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(work),
                                 "--no-compile", *deps], capture_output=True, text=True)
        if result.returncode != 0:
            raise BuildError("Installing the app's packages failed:\n" + result.stderr[-2000:])
        for bad in list(work.rglob("*.so")) + list(work.rglob("*.pyd")):
            print(f"  ! {bad.name} is compiled for this computer, not for Android: it will not load on the phone.")
    runtime = Path(__file__).parent
    main = ('"""Written by mobix build: starts the app on the phone."""\nimport os\n\n'
            f'os.environ.setdefault("MOBIX_SETTINGS_MODULE", "{settings_module(project)}")\n\n'
            "import mobix\n\nmobix.run()\n")
    with zipfile.ZipFile(assets / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        _zip_tree(z, project, "")
        if not (project / "main.py").exists():
            z.writestr("main.py", main)
        _zip_tree(z, runtime, "mobix", skip={"templates", "client", "fonts", "webadmin.py", "build.py"})
        _zip_tree(z, work, "site-packages")


def build_native(project: Path, target: str = "apk", archs: list[str] | None = None,
                 clean: bool = False, sign: bool = True, universal: bool = False) -> list[Path]:
    """Build an APK (to install) or an AAB (for Google Play) with Mobix's own client."""
    import time

    from .build import ask_password, signing_config

    if target not in ("apk", "aab"):
        raise BuildError(f"Unknown target '{target}'. Use 'apk' or 'aab'.")
    wanted = archs or ["arm64-v8a"]
    if "armeabi-v7a" in wanted:
        print("  armeabi-v7a (old 32-bit phones) is left out: Python's official Android build has no 32-bit ARM.")
    archs = [a for a in wanted if a in ABIS]
    if not archs:
        raise BuildError("Python's Android build exists for arm64-v8a and x86_64 only.")
    from .toolchain import ToolchainError, ensure

    try:
        flutter, tool_env = ensure()
    except ToolchainError as e:
        raise BuildError(str(e)) from e
    stage = project / "build" / "mobix-native"
    client = stage / "client"
    if clean and stage.exists():
        shutil.rmtree(stage)
    src = client_source()
    shutil.copytree(src, client, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("build", ".dart_tool", "jniLibs", "assets", "python"))
    for abi in archs:
        stage_python(client, abi)
    stage_app(project, client)
    platforms = ",".join(ABIS[a][1] for a in archs)
    name = settings.APP_ID.split(".")[-1]
    cmd = [flutter, "build", target, "--release", "--no-tree-shake-icons", "--target-platform", platforms,
           "--build-name", str(settings.VERSION), "--build-number", str(int(settings.BUILD_NUMBER)),
           "--android-project-arg", f"mobixAppId={settings.APP_ID}",
           "--android-project-arg", f"mobixAppName={settings.APP_NAME}"]
    if target == "apk" and len(archs) > 1 and not universal:
        cmd.append("--split-per-abi")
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
    print(f"  Building {settings.APP_NAME} {settings.VERSION} ({target.upper()}, {', '.join(archs)}) …")
    started = time.monotonic()
    subprocess.run([flutter, "pub", "get"], cwd=client, check=True, env=env, stdout=subprocess.DEVNULL)
    if subprocess.run(cmd, cwd=client, env=env).returncode != 0:
        raise BuildError("The Flutter build failed (see the output above). 'mobix doctor' checks your setup.")
    out = client / "build" / "app" / "outputs"
    files = sorted((out / ("flutter-apk" if target == "apk" else "bundle")).rglob(f"*-release.{target}"))
    if target == "apk" and len(files) > 1:   # with --split-per-abi Flutter also leaves a universal app-release.apk
        files = [f for f in files if f.name != "app-release.apk"] or files
    if not files:
        raise BuildError(f"The build finished but no .{target} was found in {out}")
    dist = project / "dist"
    dist.mkdir(exist_ok=True)
    copied = []
    for f in files:
        abi = next((a for a in ABIS if a in f.name), None)
        if target == "apk" and abi is None and len(archs) == 1:
            abi = archs[0]
        suffix = f"-{abi}" if target == "apk" and abi else ""
        dest = dist / f"{name}-{settings.VERSION}{suffix}.{target}"
        shutil.copy2(f, dest)
        copied.append(dest)
        print(f"  ✔ {dest.relative_to(project)}  ({dest.stat().st_size / 1_000_000:.1f} MB)")
    minutes, seconds = divmod(int(time.monotonic() - started), 60)
    print(f"  Built in {minutes} min {seconds} s.")
    return copied


__all__ = ["build_native", "client_source", "android_python", "_ignore"]
