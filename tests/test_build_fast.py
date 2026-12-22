"""Fast rebuilds: after one full build only app.zip is swapped inside the kept APK (no Flutter, no Gradle)."""

import io
import json
import os
import sys
import zipfile

import pytest

from mobix import build_native as bn
from mobix.conf import settings

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the fake build tools are shell scripts")


def _fake_tools(tmp_path):
    """zipalign and apksigner stand-ins: copy the file, and mark the signed one."""
    bt = tmp_path / "sdk" / "build-tools" / "36.0.0"
    bt.mkdir(parents=True)
    (bt / "zipalign").write_text(f"#!{sys.executable}\nimport shutil, sys\nshutil.copy(sys.argv[-2], sys.argv[-1])\n")
    (bt / "apksigner").write_text(
        f"#!{sys.executable}\nimport shutil, sys, zipfile\n"
        "a = sys.argv\nout, src = a[a.index('--out') + 1], a[-1]\nshutil.copy(src, out)\n"
        "with zipfile.ZipFile(out, 'a') as z: z.writestr('META-INF/CERT.SF', 'signed ' + ' '.join(a[2:]))\n")
    for f in bt.iterdir():
        f.chmod(0o755)
    return {"ANDROID_HOME": str(tmp_path / "sdk"), "PATH": os.environ.get("PATH", ""), "ANDROID_USER_HOME": str(tmp_path)}


def _shell(path, app=b"old app"):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AndroidManifest.xml", b"manifest")
        so = zipfile.ZipInfo("lib/arm64-v8a/libpython3.14.so")
        so.compress_type = zipfile.ZIP_STORED
        z.writestr(so, b"\x7fELF" + b"0" * 100)
        z.writestr(zipfile.ZipInfo("assets/mobix/app.zip"), app)
        z.writestr("META-INF/CERT.SF", "old signature")
        z.writestr("META-INF/MANIFEST.MF", "old")


def test_repack_swaps_app_zip_and_signs_again(tmp_path, monkeypatch):
    env = _fake_tools(tmp_path)
    monkeypatch.setenv("ANDROID_USER_HOME", str(tmp_path))
    (tmp_path / "debug.keystore").write_bytes(b"k")
    shell, app, out = tmp_path / "shell.apk", tmp_path / "app.zip", tmp_path / "out.apk"
    _shell(shell)
    app.write_bytes(b"new app")
    ks = bn.debug_keystore({**env, "ANDROID_USER_HOME": str(tmp_path)})
    bn.repack(shell, app, out, bn._build_tools(env), env, {"keystore": str(ks), "alias": "androiddebugkey"})
    with zipfile.ZipFile(out) as z:
        assert z.read("assets/mobix/app.zip") == b"new app"
        assert z.read("AndroidManifest.xml") == b"manifest"
        assert z.getinfo("lib/arm64-v8a/libpython3.14.so").compress_type == zipfile.ZIP_STORED  # stays uncompressed
        assert "META-INF/MANIFEST.MF" not in z.namelist()
        assert "androiddebugkey" in z.read("META-INF/CERT.SF").decode()   # the new signature, not the old one
    assert not list(tmp_path.glob("out.apk.*"))   # no temporary files left


def test_repack_signs_with_the_upload_key(tmp_path):
    env = _fake_tools(tmp_path)
    shell, app, out = tmp_path / "shell.apk", tmp_path / "app.zip", tmp_path / "out.apk"
    _shell(shell)
    app.write_bytes(b"x")
    bn.repack(shell, app, out, bn._build_tools(env), env, {"keystore": "/keys/upload.jks", "alias": "upload"})
    with zipfile.ZipFile(out) as z:
        sig = z.read("META-INF/CERT.SF").decode()
    assert "/keys/upload.jks" in sig and "env:MOBIX_SIGN_PASSWORD" in sig   # the password never on the command line


def test_shell_key_changes_with_what_is_inside_the_apk(project, monkeypatch):
    base = bn.shell_key(["arm64-v8a"], False)
    assert base == bn.shell_key(["arm64-v8a"], False)
    assert base != bn.shell_key(["arm64-v8a", "x86_64"], False)
    monkeypatch.setattr(settings, "VERSION", "9.9.9", raising=False)
    assert base != bn.shell_key(["arm64-v8a"], False)


def test_second_build_reuses_the_flutter_part(project, tmp_path, monkeypatch):
    """No Flutter, no Gradle: only app.zip is new."""
    env = _fake_tools(tmp_path)
    monkeypatch.setenv("ANDROID_USER_HOME", str(tmp_path))
    (tmp_path / "debug.keystore").write_bytes(b"k")
    monkeypatch.setattr("mobix.toolchain.ensure", lambda **kw: ("flutter-not-needed", env))
    monkeypatch.setattr(bn, "prebuilt_bridge", lambda abi: tmp_path)
    monkeypatch.setattr(bn, "install_packages", lambda work, deps: work.mkdir(parents=True, exist_ok=True))
    calls, real_run = [], bn.subprocess.run
    monkeypatch.setattr(bn.subprocess, "run", lambda cmd, **kw: (calls.append(cmd), real_run(cmd, **kw))[1])
    shells = project / "build" / "mobix-native" / "shell"
    shells.mkdir(parents=True)
    name = f"{settings.APP_ID.split('.')[-1]}-{settings.VERSION}-arm64-v8a.apk"
    _shell(shells / name)
    (shells / "shells.json").write_text(json.dumps({"parts": bn.shell_parts(["arm64-v8a"], False), "files": [name]}))
    (project / "notes" / "views.py").write_text((project / "notes" / "views.py").read_text() + "\n# changed\n")
    files = bn.build_native(project, sign=False)
    assert [f.name for f in files] == [name]
    assert not any("flutter" in str(c[0]) for c in calls)              # Flutter was not run
    with zipfile.ZipFile(files[0]) as z, zipfile.ZipFile(io.BytesIO(z.read("assets/mobix/app.zip"))) as app:
        assert "# changed" in app.read("notes/views.py").decode()
        assert "mobix/app.py" in app.namelist()


def test_ndk_is_installed_again_after_a_broken_download(tmp_path, monkeypatch):
    """Gradle's own NDK download failed once in CI ("Error reading Zip content"); sdkmanager tries again."""
    from mobix import toolchain

    sdk = tmp_path / "sdk"
    tools = sdk / "cmdline-tools" / "latest" / "bin"
    tools.mkdir(parents=True)
    tries = tmp_path / "tries"
    (tools / "sdkmanager").write_text(
        f"#!{sys.executable}\nimport pathlib, sys\nt = pathlib.Path({str(tries)!r})\n"
        "n = int(t.read_text()) + 1 if t.exists() else 1\nt.write_text(str(n))\n"
        f"ndk = pathlib.Path({str(sdk)!r}) / 'ndk' / {toolchain.NDK_VERSION!r}\nndk.mkdir(parents=True, exist_ok=True)\n"
        "if n == 1:\n    (ndk / 'half.zip').write_text('broken')\n    sys.exit(1)\n"
        "(ndk / 'source.properties').write_text('Pkg.Revision = 28.2')\n")
    (tools / "sdkmanager").chmod(0o755)
    toolchain.ensure_ndk(sdk, tmp_path)
    ndk = sdk / "ndk" / toolchain.NDK_VERSION
    assert tries.read_text() == "2" and (ndk / "source.properties").exists() and not (ndk / "half.zip").exists()
    toolchain.ensure_ndk(sdk, tmp_path)               # already there: nothing to do
    assert tries.read_text() == "2"


def test_why_a_full_build(project):
    parts = bn.shell_parts(["arm64-v8a"], False)
    assert bn._why_full({}, parts) == "the first build of this project"
    old = json.loads(json.dumps(parts))
    old["version"] = "0.0.9"
    old["client"]["pubspec.yaml"] = "different"
    assert bn._why_full(old, parts) == "version, Mobix's client (pubspec.yaml) changed"


def test_debug_key_is_made_when_missing(tmp_path):
    """No ~/.android/debug.keystore yet: keytool makes Android's usual debug key there."""
    import shutil

    if not shutil.which("keytool"):
        pytest.skip("no keytool")
    env = {"ANDROID_USER_HOME": str(tmp_path / "android"), "PATH": os.environ["PATH"]}
    ks = bn.debug_keystore(env)
    assert ks == tmp_path / "android" / "debug.keystore" and ks.exists()
    assert bn.debug_keystore(env) == ks          # found, not made again
