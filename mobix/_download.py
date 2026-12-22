"""Downloads that survive a bad connection, and folder moves that survive an antivirus.

`mobix build apk` fetches a few hundred MB the first time. A connection that drops halfway, or
Windows Defender holding a file of a folder that was just unpacked, must not fail the build: a
download continues from where it stopped, is checked for its full length, and a move is tried again.
"""

from __future__ import annotations

import http.client
import os
import shutil
import stat
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

TRIES = 6
WAIT = 1.5          # seconds before the second try, doubled each time


class DownloadError(OSError):
    pass


def _wait(attempt: int) -> None:
    time.sleep(min(20.0, WAIT * 2 ** (attempt - 1)))


def fetch(url: str, dest: Path, label: str = "", tries: int | None = None, timeout: float = 60,
          quiet: bool = False) -> Path:
    """Download ``url`` to ``dest``. A broken connection is picked up where it stopped, ``tries`` times."""
    from ._tls import context

    tries = tries or TRIES
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.unlink(missing_ok=True)      # bytes of an earlier run may be of another version
    ctx = context()
    tag = ""
    total = 0
    error: Exception | None = None
    show = not quiet and sys.stdout.isatty()
    for attempt in range(1, tries + 1):
        have = part.stat().st_size if part.exists() else 0
        request = urllib.request.Request(url, headers={"User-Agent": "mobix"})
        if have and tag:
            request.add_header("Range", f"bytes={have}-")
            request.add_header("If-Range", tag)
        else:
            have = 0
        try:
            with urllib.request.urlopen(request, context=ctx, timeout=timeout) as r:
                if r.status != 206:   # the whole file again (no ranges, or it changed)
                    have = 0
                etag = r.headers.get("ETag") or ""
                tag = etag if etag and not etag.startswith("W/") else (r.headers.get("Last-Modified") or "")
                length = r.headers.get("Content-Length")
                total = have + int(length) if length else 0
                with open(part, "ab" if have else "wb") as f:
                    done = have
                    while chunk := r.read(1 << 18):
                        f.write(chunk)
                        done += len(chunk)
                        if show and total:
                            print(f"\r    {done * 100 // total:3d}%  {done >> 20} / {total >> 20} MB", end="", flush=True)
            if total and done != total:   # http.client ends a cut-off body without an error
                raise DownloadError(f"the connection closed after {done:,} of {total:,} bytes")
            if show and total:
                print()
            replace(part, dest)
            return dest
        except urllib.error.HTTPError as e:
            if e.code == 416:             # nothing after what we have: start over
                part.unlink(missing_ok=True)
                tag = ""
            elif e.code < 500 and e.code not in (408, 425, 429):
                raise DownloadError(f"{label or url}: the server answered {e.code} {e.reason} ({url})") from e
            error = e
        except (OSError, http.client.HTTPException) as e:
            error = e
        if attempt < tries:
            if show and total:
                print()
            if not quiet:
                print(f"  ! {label or 'Download'}: {error}. Trying again ({attempt + 1} of {tries}) …", flush=True)
            _wait(attempt)
    part.unlink(missing_ok=True)
    raise DownloadError(f"{label or url} could not be downloaded after {tries} tries ({error}). "
                        "Check the internet connection and run the command again.") from error


def fetch_archive(url: str, dest: Path, label: str = "", **kw: Any) -> Path:
    """``fetch`` a .zip / .tar.* and make sure it opens; a damaged one is downloaded once more."""
    for last in (False, True):
        fetch(url, dest, label, **kw)
        problem = damaged(dest)
        if not problem:
            return dest
        dest.unlink(missing_ok=True)
        if last:
            raise DownloadError(f"{label or url}: the downloaded file is damaged ({problem}).")
        print(f"  ! {label or url}: the downloaded file is damaged ({problem}), downloading it again …", flush=True)
    raise AssertionError("unreachable")


def damaged(archive: Path) -> str:
    """Why this archive can't be used, or an empty string."""
    try:
        if archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.infolist()
        else:
            with tarfile.open(archive) as t:
                t.next()
        return ""
    except (OSError, EOFError, zipfile.BadZipFile, tarfile.TarError, ValueError) as e:
        return str(e) or type(e).__name__


# ------------------------------------------------------------ files another program holds for a moment

def patient(action: Callable[[], Any], seconds: float = 20.0) -> Any:
    """Run ``action``; on Windows' "Access is denied" / "used by another process" try again for a while."""
    end = time.monotonic() + seconds
    pause = 0.1
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() >= end:
                raise
            time.sleep(pause)
            pause = min(1.0, pause * 1.6)


def rmtree(path: Path) -> None:
    """Remove a folder, read-only files (git's objects) included."""
    if not path.exists():
        return

    def unlock(func: Callable[[str], Any], name: str, _exc: Any) -> None:
        try:
            os.chmod(name, stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if os.path.isdir(name) else 0))
            patient(lambda: func(name), 5)
        except FileNotFoundError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=unlock)
    else:
        shutil.rmtree(path, onerror=unlock)


def replace(src: Path, dest: Path) -> None:
    """Move a file or folder over ``dest``. A folder that stays locked is copied instead."""
    if dest.is_dir():
        rmtree(dest)
    try:
        patient(lambda: os.replace(src, dest))
    except PermissionError:
        if not src.is_dir():
            raise
        shutil.copytree(src, dest, dirs_exist_ok=True, symlinks=True)
        shutil.rmtree(src, ignore_errors=True)


__all__ = ["fetch", "fetch_archive", "damaged", "patient", "rmtree", "replace", "DownloadError"]
