import json
import shutil
import subprocess
import sys

import pytest

from mobix.build import create_keystore, signing_config, stage_project
from mobix.cli import main
from mobix.scaffold import create_project, find_project


def test_new_validates(tmp_path, capsys):
    assert main(["new", "1bad", str(tmp_path / "x")]) == 1
    assert main(["new", "shop", str(tmp_path / "shop"), "--id", "Bad.ID"]) == 1
    assert main(["new", "shop", str(tmp_path / "shop"), "--id", "uz.xudikk.shop"]) == 0
    text = (tmp_path / "shop" / "shop" / "settings.py").read_text()
    assert 'APP_ID = "uz.xudikk.shop"' in text and 'APP_NAME = "Shop"' in text
    assert (tmp_path / "shop" / ".gitignore").exists()
    assert (tmp_path / "shop" / "assets" / "icon.png").read_bytes()[:4] == b"\x89PNG"
    assert main(["new", "shop", str(tmp_path / "shop")]) == 1  # not empty


def test_generated_project_compiles(tmp_path):
    path = create_project("my-app", directory=str(tmp_path / "a"))
    for f in path.glob("*.py"):
        compile(f.read_text(), str(f), "exec")
    assert find_project(str(path / "assets")) == path


def test_stage_bundles_runtime(project):
    pytest.importorskip("flet")
    stage = stage_project(project)
    assert (stage / "main.py").exists() and (stage / "mobix" / "app.py").exists()
    assert not (stage / "mobix" / "templates").exists()
    assert not (stage / "mobix" / "webadmin.py").exists()  # the admin website is not part of the app
    assert not (stage / "build").exists()
    toml = (stage / "pyproject.toml").read_text()
    assert '"flet==1.1.4"' in toml and 'product = "Mysite"' in toml
    if sys.version_info >= (3, 11):
        import tomllib

        tomllib.loads(toml)  # valid TOML


def test_stage_keeps_flet_build_folder_between_builds(project):
    pytest.importorskip("flet")
    stage = stage_project(project)
    marker = stage / "build" / "flutter" / "pubspec.yaml"   # Flet's generated Flutter project
    marker.parent.mkdir(parents=True)
    marker.write_text("cached")
    (project / "extra.py").write_text("X = 1\n")
    stage_project(project)
    assert marker.read_text() == "cached"          # second build reuses it: no new download, no full rebuild
    assert (stage / "extra.py").exists()
    (project / "extra.py").unlink()
    stage_project(project)
    assert not (stage / "extra.py").exists()      # app files are always fresh
    stage_project(project, clean=True)
    assert not marker.exists()                    # --clean starts over


def test_toolchain_report(monkeypatch, tmp_path):
    from mobix import toolchain

    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    for name in ("ANDROID_HOME", "ANDROID_SDK_ROOT", "JAVA_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    monkeypatch.setattr(toolchain, "_os", lambda: "linux")
    assert [path for _, path, _ in toolchain.report()] == [None, None, None]
    (tmp_path / "flutter" / toolchain.FLUTTER_VERSION / "bin" / "flutter").parent.mkdir(parents=True)
    (tmp_path / "flutter" / toolchain.FLUTTER_VERSION / "bin" / "flutter").write_text("")
    (tmp_path / "Android" / "sdk" / "platform-tools").mkdir(parents=True)
    (tmp_path / "java" / "jdk-17" / "bin").mkdir(parents=True)
    (tmp_path / "java" / "jdk-17" / "bin" / "java").write_text("")
    assert all(path for _, path, _ in toolchain.report())
    env = toolchain.tool_env(tmp_path / "Android" / "sdk", tmp_path / "java" / "jdk-17")
    assert env["ANDROID_HOME"].endswith("sdk") and env["JAVA_HOME"].endswith("jdk-17")


def test_native_build_leaves_out_duplicates_and_tests(tmp_path):
    from pathlib import Path

    from mobix.build_native import _native_libs, _skip

    for name in ("libpython3.14.so", "libpython3.so", "libcrypto.so", "libcrypto_python.so", "libz_extra.so"):
        (tmp_path / name).write_text("")
    assert [p.name for p in _native_libs(tmp_path)] == ["libcrypto_python.so", "libpython3.14.so", "libz_extra.so"]
    assert _skip(Path("lib-dynload/_testcapi.cpython-314-x86_64-linux-android.so"))
    assert _skip(Path("config-3.14-x86_64-linux-android/Makefile"))
    assert _skip(Path("test/test_os.py")) and _skip(Path("tkinter/__init__.py"))
    assert not _skip(Path("lib-dynload/_ssl.cpython-314-x86_64-linux-android.so"))
    assert not _skip(Path("json/__init__.py"))


def test_native_stage_app_zip(project, monkeypatch):
    import zipfile

    from mobix import build_native

    monkeypatch.setattr(build_native.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    client = project / "build" / "client"
    build_native.stage_app(project, client)
    names = zipfile.ZipFile(client / "android/app/src/main/assets/mobix/app.zip").namelist()
    assert "main.py" in names and "mobix/app.py" in names and "mobix/render/page.py" in names
    assert not any(n.startswith(("mobix/client/", "mobix/templates/", "build/", "dist/")) for n in names)
    assert not any(n.endswith((".jks", ".keystore")) for n in names)


def test_client_sources_ship_with_mobix():
    from mobix.build_native import client_source

    src = client_source()
    assert (src / "pubspec.yaml").exists() and (src / "android" / "app" / "src" / "main" / "cpp" / "mobixpy.c").exists()

def test_keystore_password_never_written(project, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))       # Path.home() on Windows
    secret = "test-only-pass-123"
    monkeypatch.setenv("MOBIX_KEYSTORE_PASSWORD", secret)
    ks = create_keystore(project)
    assert ks.exists() and ks.parent == tmp_path / "home" / ".mobix" / "keys"
    cfg = json.loads((project / ".mobix" / "signing.json").read_text())
    assert cfg["keystore"] == str(ks) and secret not in json.dumps(cfg)
    assert signing_config(project)["alias"] == "upload"
    listing = subprocess.run(["keytool", "-list", "-keystore", str(ks), "-storepass:env", "MOBIX_KEYSTORE_PASSWORD"],
                             capture_output=True, text=True)
    assert "upload" in listing.stdout


def test_cli_entrypoint():
    out = subprocess.run([sys.executable, "-m", "mobix", "--version"], capture_output=True, text=True)
    assert out.stdout.strip() == "mobix 0.10.0 (by Xudoyberdi Egamberdiyev)"


def test_build_commands_are_separate():
    from pathlib import Path

    from mobix.build import _abi_of
    from mobix.cli import make_parser

    p = make_parser()
    a = p.parse_args(["build", "apk", "--universal"])
    assert a.target == "apk" and a.universal and not a.debug_sign
    b = p.parse_args(["build", "aab", "--arch", "arm64-v8a"])
    assert b.target == "aab" and b.arch == ["arm64-v8a"] and not b.debug_sign
    with pytest.raises(SystemExit):
        p.parse_args(["build", "aab", "--universal"])
    assert _abi_of(Path("app-arm64-v8a-release.apk")) == "arm64-v8a"
    assert _abi_of(Path("app-armeabi-v7a-release.apk")) == "armeabi-v7a"
    assert _abi_of(Path("app-release.apk")) == "universal"


def test_package_metadata_is_valid_for_pypi():
    import pathlib

    trove = pytest.importorskip("trove_classifiers")
    if sys.version_info < (3, 11):
        pytest.skip("tomllib needs Python 3.11")
    import tomllib

    meta = tomllib.loads((pathlib.Path(__file__).parents[1] / "pyproject.toml").read_text())["project"]
    bad = [c for c in meta["classifiers"] if c not in trove.classifiers]
    assert not bad, f"PyPI rejects these classifiers: {bad}"
    assert meta["authors"][0]["name"] == "Xudoyberdi Egamberdiyev"


@pytest.mark.skipif(sys.platform == "win32", reason="the fake adb is a shell script")
def test_build_apk_install(project, tmp_path, monkeypatch, capsys):
    """--install: the phone is looked for before the build, its processor decides what is built."""
    from mobix import _net, build_native, cli

    log = tmp_path / "log"
    adb = tmp_path / "adb"

    def fake_adb(abi="arm64-v8a", devices="R5CX\\tdevice", install="Success"):
        adb.write_text(f"""#!/bin/sh
echo "$@" >> {log}
case "$*" in
  devices) printf "List of devices attached\\n{devices}\\n";;
  *cpu.abi) echo {abi};;
  *product.model) echo "Redmi Note 12";;
  *install*) echo "{install}";;
esac
""")
        adb.chmod(0o755)
    monkeypatch.setattr(_net, "find_adb", lambda: str(adb))
    built = []

    def fake_build(project, target, archs=None, **kw):
        built.append(archs)
        return [project / "dist" / f"mysite-0.1.0-{a}.apk" for a in archs]
    monkeypatch.setattr(build_native, "build_native", fake_build)
    fake_adb()
    assert cli.main(["build", "apk", "--install"]) == 0
    out = capsys.readouterr().out
    assert built == [["arm64-v8a"]] and "Redmi Note 12" in out and "and open" in out
    text = log.read_text()
    assert "install -r" in text and "mysite-0.1.0-arm64-v8a.apk" in text and "monkey -p" in text
    fake_adb(abi="x86_64")
    assert cli.main(["build", "apk", "--install", "--arch", "arm64-v8a"]) == 0
    assert built[-1] == ["arm64-v8a", "x86_64"] and "-x86_64.apk" in log.read_text()
    for kw, words in (({"devices": ""}, "No phone found"), ({"abi": "armeabi-v7a"}, "32-bit")):
        fake_adb(**kw)
        before = len(built)
        assert cli.main(["build", "apk", "--install"]) == 1
        assert words in capsys.readouterr().err and len(built) == before      # said before the build, not after
    fake_adb(install="Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: signatures do not match]")
    assert cli.main(["build", "apk", "--install"]) == 1
    assert "another key" in capsys.readouterr().err


def test_a_used_but_unlisted_permission_is_named(project, capsys):
    from mobix import cli
    from mobix.phone import missing_permissions

    assert missing_permissions(project) == []
    (project / "extra.py").write_text("def v(request):\n    request.get_location(print)\n    request.notify('x')\n")
    assert missing_permissions(project) == ["location", "notifications"]
    cli.main(["check"])
    assert '"notifications" to ANDROID_PERMISSIONS' in capsys.readouterr().out
