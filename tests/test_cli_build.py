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
    text = (tmp_path / "shop" / "settings.py").read_text()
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
    stage = stage_project(project)
    assert (stage / "main.py").exists() and (stage / "mobix" / "app.py").exists()
    assert not (stage / "mobix" / "templates").exists()
    assert not (stage / "mobix" / "webadmin.py").exists()  # the admin website is not part of the app
    assert not (stage / "build").exists()
    toml = (stage / "pyproject.toml").read_text()
    assert '"flet==1.1.4"' in toml and 'product = "Notes"' in toml
    if sys.version_info >= (3, 11):
        import tomllib

        tomllib.loads(toml)  # valid TOML


@pytest.mark.skipif(not shutil.which("keytool"), reason="needs a JDK")
def test_keystore_password_never_written(project, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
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
    assert out.stdout.strip() == "mobix 0.5.0 (by Xudoyberdi Egamberdiyev)"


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
