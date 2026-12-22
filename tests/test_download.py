"""The first `mobix build apk` on a bad connection: broken downloads go on, broken builds are run again."""

import http.server
import io
import os
import stat
import subprocess
import sys
import threading
import zipfile

import pytest

from mobix import _download as dl
from mobix import build_native as bn
from mobix import toolchain
from mobix._elf import strip


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(dl, "WAIT", 0.01)


@pytest.fixture
def serve():
    """serve(data, cuts) -> (url, requests): the first answers stop after ``cuts`` bytes."""
    servers = []

    def start(data, cuts=(), ranges=True, status=None):
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                start_at = 0
                want = self.headers.get("Range")
                seen.append(want)
                if status:
                    self.send_response(status)
                    self.end_headers()
                    return
                if want and ranges:
                    start_at = int(want[6:-1])
                    self.send_response(206)
                else:
                    self.send_response(200)
                body = data[start_at:]
                self.send_header("ETag", '"v1"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                n = len(seen) - 1
                self.wfile.write(body[:cuts[n]] if n < len(cuts) else body)

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_port}/file.zip", seen
    yield start
    for s in servers:
        s.shutdown()


def _zip(size=2_000_000):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("jdk-17/bin/java", os.urandom(1000) * (size // 1000))
    return b.getvalue()


@pytest.mark.parametrize("ranges", [True, False])
def test_a_cut_off_download_goes_on(serve, tmp_path, ranges):
    """0.7.3 took the cut-off file for a whole one: the build stopped with BadZipFile, and the next run worked."""
    data = _zip()
    url, seen = serve(data, cuts=(1_200_000, 300_000), ranges=ranges)
    out = dl.fetch_archive(url, tmp_path / "a.zip", "Java 17")
    assert out.read_bytes() == data and len(seen) == 3
    if ranges:
        assert seen[1] == "bytes=1200000-"       # only the missing part is asked for
    assert not list(tmp_path.glob("*.part"))


def test_gives_up_with_a_clear_message(serve, tmp_path):
    url, seen = serve(b"x" * 100, cuts=(1,) * 50, ranges=False)
    with pytest.raises(dl.DownloadError, match="could not be downloaded after 3 tries.*internet connection"):
        dl.fetch(url, tmp_path / "a.zip", "Java 17", tries=3)
    assert len(seen) == 3
    url, seen = serve(b"", status=404)
    with pytest.raises(dl.DownloadError, match="answered 404"):
        dl.fetch(url, tmp_path / "a.zip", "Java 17")
    assert len(seen) == 1                        # not there: trying again would not help


def test_a_damaged_archive_is_downloaded_again(serve, tmp_path):
    url, seen = serve(b"<html>please sign in to the Wi-Fi</html>")
    with pytest.raises(dl.DownloadError, match="damaged"):
        dl.fetch_archive(url, tmp_path / "a.zip", "Java 17")
    assert len(seen) == 2 and not (tmp_path / "a.zip").exists()


def test_a_locked_folder_is_waited_for(tmp_path, monkeypatch):
    """Windows Defender holds a file of a folder just unpacked: os.replace says "Access is denied" for a moment."""
    src, dest = tmp_path / "new", tmp_path / "flutter"
    (src / "bin").mkdir(parents=True)
    (src / "bin" / "flutter").write_text("new")
    dest.mkdir()
    (dest / "old").write_text("")
    real, calls = os.replace, []

    def locked(a, b):
        calls.append(a)
        if len(calls) < 4:
            raise PermissionError(13, "Access is denied")
        return real(a, b)
    monkeypatch.setattr(dl.os, "replace", locked)
    dl.replace(src, dest)
    assert (dest / "bin" / "flutter").read_text() == "new" and not (dest / "old").exists()


def test_read_only_files_are_removed(tmp_path):
    d = tmp_path / "clone" / ".git" / "objects"
    d.mkdir(parents=True)
    f = d / "pack"
    f.write_text("x")
    f.chmod(stat.S_IREAD)
    dl.rmtree(tmp_path / "clone")
    assert not (tmp_path / "clone").exists()
    dl.rmtree(tmp_path / "clone")                # not there: fine


# --------------------------------------------------------------- Gradle

def _fake_build(tmp_path, outputs):
    """A `flutter build` that prints outputs[n] on run n and works after the last one."""
    script, count = tmp_path / "fake.py", tmp_path / "count"
    script.write_text(
        f"import pathlib, os, sys\nc = pathlib.Path({str(count)!r})\nn = int(c.read_text()) if c.exists() else 0\n"
        f"c.write_text(str(n + 1))\nouts = {outputs!r}\nprint('opts', os.environ.get('GRADLE_OPTS', ''))\n"
        "if n < len(outs):\n    print(outs[n])\n    sys.exit(1)\nprint('Built')\n")
    return [sys.executable, str(script)], count


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)


def test_a_network_error_in_gradle_is_tried_again(tmp_path, capsys, no_wait):
    # From a real build: Maven answered 429 and the whole build stopped.
    cmd, count = _fake_build(tmp_path, [
        "> Could not GET 'https://repo.maven.apache.org/x.pom'. Received status code 429 from server: Too Many Requests",
        "java.nio.file.AccessDeniedException: C:\\x\\build"])
    bn.run_flutter(cmd, tmp_path, dict(os.environ), tmp_path / "build.log")
    out = capsys.readouterr().out
    assert count.read_text() == "3" and "continuing by itself (2 of 3)" in out and "(3 of 3)" in out
    assert "Too Many Requests" in (tmp_path / "build.log").read_text()


def test_too_little_memory_gets_a_smaller_gradle(tmp_path, capsys, no_wait):
    cmd, _ = _fake_build(tmp_path, ["There is insufficient memory for the Java Runtime Environment to continue."])
    bn.run_flutter(cmd, tmp_path, dict(os.environ), tmp_path / "build.log")
    assert "opts -Dorg.gradle.jvmargs=-Xmx1536m" in capsys.readouterr().out.replace("  ", " ")


def test_a_real_error_is_not_tried_again(tmp_path, no_wait):
    cmd, count = _fake_build(tmp_path, ["e: MainActivity.kt: Unresolved reference 'foo'"] * 5)
    with pytest.raises(bn.BuildError, match="build.log"):
        bn.run_flutter(cmd, tmp_path, dict(os.environ), tmp_path / "build.log")
    assert count.read_text() == "1"


def test_half_a_gradle_is_removed(tmp_path):
    dists = tmp_path / "wrapper" / "dists"
    broken, whole = dists / "gradle-9.5.0-bin" / "abc", dists / "gradle-8.0-bin" / "def"
    for d in (broken, whole):
        d.mkdir(parents=True)
    (broken / "gradle-9.5.0-bin.zip").write_text("half")
    (whole / "gradle-8.0-bin.zip.ok").write_text("")
    bn._drop_broken_gradle("java.util.zip.ZipException: zip END header not found", {"GRADLE_USER_HOME": str(tmp_path)})
    assert not broken.exists() and whole.exists()


# ------------------------------------------------------------------ tools

def test_old_java_is_passed_over(tmp_path, monkeypatch):
    exe = "java.exe" if os.name == "nt" else "java"
    monkeypatch.setattr(toolchain.Path, "home", lambda: tmp_path)
    for name, version in (("jdk8", "1.8.0_402"), ("java/jdk-17.0.9", "17.0.9")):
        (tmp_path / name / "bin").mkdir(parents=True)
        (tmp_path / name / "bin" / exe).write_text("")
        (tmp_path / name / "release").write_text(f'JAVA_VERSION="{version}"\n')
    monkeypatch.setenv("JAVA_HOME", str(tmp_path / "jdk8"))
    assert toolchain.java_version(tmp_path / "jdk8") == 8
    assert toolchain.find_jdk() == tmp_path / "java" / "jdk-17.0.9"


@pytest.mark.skipif(sys.platform != "linux", reason="needs gcc and an ELF system")
def test_strip_keeps_a_library_working(tmp_path):
    import ctypes
    import shutil

    if not shutil.which("gcc"):
        pytest.skip("no gcc")
    (tmp_path / "a.c").write_text("static int s = 7; int zz[999]; int f(int x) { return x * s + zz[3]; }\n"
                                  "__attribute__((constructor)) void c(void) { s = 8; }\n")
    subprocess.run(["gcc", "-g3", "-shared", "-fPIC", "-o", tmp_path / "a.so", tmp_path / "a.c"], check=True)
    data = (tmp_path / "a.so").read_bytes()
    small = strip(data)
    assert len(small) < len(data) * 0.7 and b".debug_info" not in small and strip(small) == small
    (tmp_path / "b.so").write_bytes(small)
    assert ctypes.CDLL(str(tmp_path / "b.so")).f(5) == 40
    assert strip(b"not a library") == b"not a library"
