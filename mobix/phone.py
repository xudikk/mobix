"""The phone's camera, files, location and notifications.

Views use them through the request:

    request.take_photo(lambda photo: save(photo))              # the camera app
    request.pick_image(lambda pictures: ..., multiple=True)    # Android's photo picker
    request.pick_file(lambda f: ..., types=["application/pdf"])
    request.get_location(lambda here: show(here.latitude, here.longitude))
    request.notify("Tea is ready", at=datetime.now() + timedelta(minutes=5), route="/timer")

Photos and files need no permission: Android's own screens hand over only what the person chose.
Location and notifications do, once in ``settings.py`` (``ANDROID_PERMISSIONS = ["location",
"notifications"]``); the phone asks the person the first time.

In the preview window on a computer a file dialog stands in for the camera and the pickers,
``PREVIEW_LOCATION`` for the position, and a message in the window for a notification.
"""

from __future__ import annotations

import datetime as _dt
import mimetypes
import os
import random
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .conf import data_dir, settings
from .i18n import gettext

# Short names for ANDROID_PERMISSIONS. Full names ("android.permission.X") work too.
PERMISSIONS = {
    "location": ["android.permission.ACCESS_COARSE_LOCATION", "android.permission.ACCESS_FINE_LOCATION"],
    "approximate_location": ["android.permission.ACCESS_COARSE_LOCATION"],
    "notifications": ["android.permission.POST_NOTIFICATIONS", "android.permission.RECEIVE_BOOT_COMPLETED"],
}
# For SYNC_BACKGROUND: wait for a connection, and go on after a restart of the phone. Android asks nobody about these.
BACKGROUND_SYNC = ["android.permission.ACCESS_NETWORK_STATE", "android.permission.RECEIVE_BOOT_COMPLETED"]


def android_permissions(names: Any = None) -> list[str]:
    """ANDROID_PERMISSIONS with the short names written out, and what SYNC_BACKGROUND and PUSH_URL need."""
    out: list[str] = []
    for name in settings.ANDROID_PERMISSIONS if names is None else names:
        full = PERMISSIONS.get(name) or ([name] if "." in name else None)
        if full is None:
            raise ValueError(f"ANDROID_PERMISSIONS: {name!r} is not known. Use {', '.join(PERMISSIONS)} or a full name "
                             "like 'android.permission.VIBRATE'.")
        out += [p for p in full if p not in out]
    if names is None and settings.SYNC_BACKGROUND:
        out += [p for p in BACKGROUND_SYNC if p not in out]
    if names is None and settings.PUSH_URL:
        out += [p for p in PERMISSIONS["notifications"] if p not in out]
    return out


def missing_permissions(project: Path) -> list[str]:
    """What the code uses and ANDROID_PERMISSIONS doesn't list (``mobix check`` and ``mobix build`` say so)."""
    import re

    have = android_permissions()
    uses = {"location": re.compile(r"\brequest\.get_location\("), "notifications": re.compile(r"\brequest\.notify\(")}
    skip = {"build", "dist", ".venv", "venv", "__pycache__", ".git"}
    code = [f.read_text(encoding="utf-8", errors="ignore") for f in project.rglob("*.py")
            if not skip & set(f.relative_to(project).parts)]
    return [name for name, used in uses.items()
            if PERMISSIONS[name][0] not in have and any(used.search(text) for text in code)]


class PhoneError(Exception):
    """``code``: denied, denied_forever, undeclared, off, timeout, no_camera, unsupported, no_push, too_big or failed."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code, self.detail = code, detail
        super().__init__(self.message)

    @property
    def message(self) -> str:
        """For the person using the app, in their language."""
        if self.code == "undeclared":       # for the developer
            return f'Add "{self.detail}" to ANDROID_PERMISSIONS in settings.py and build again.'
        if self.code == "no_push":
            return ("Push notifications work in an app made with 'mobix build', with PUSH_URL in settings.py and "
                    "google-services.json next to manage.py.")
        what = {"location": gettext("location"), "notifications": gettext("notifications"),
                "camera": gettext("camera")}.get(self.detail, self.detail)
        text = {
            "denied": gettext("The app was not allowed to use: {what}", what=what),
            "denied_forever": gettext("Allow it in the phone's settings: {what}", what=what),
            "off": gettext("Location is switched off on this phone."),
            "timeout": gettext("The phone could not find where it is. Try again outside or near a window."),
            "no_camera": gettext("This phone has no camera app."),
            "unsupported": gettext("This works on the phone only."),
        }.get(self.code)
        return text or gettext("Error: {error}", error=self.detail or self.code)


@dataclass
class PhoneFile:
    """A photo or a file the person gave. It lies in a temporary folder: ``save()`` keeps it."""

    path: str
    name: str
    mime: str = ""
    size: int = 0

    def read(self) -> bytes:
        return Path(self.path).read_bytes()

    def save(self, folder: str = "files", name: str | None = None) -> str:
        """Copy it into the app's own data (``media/<folder>/``). Returns the full path: keep it in a CharField
        and show it with ``ui.Image(src=path)``."""
        base = media_dir()
        target = (base / folder).resolve()
        if base != target and base not in target.parents:
            raise ValueError(f"save(): {folder!r} is outside the app's media folder")
        target.mkdir(parents=True, exist_ok=True)
        wanted = Path((name or self.name).replace("\\", "/")).name or "file"
        stem, ext = os.path.splitext(wanted)
        out = target / wanted
        while out.exists():
            out = target / f"{stem}-{random.randrange(16 ** 6):06x}{ext}"
        shutil.copyfile(self.path, out)
        return str(out)


@dataclass
class Location:
    latitude: float
    longitude: float
    accuracy: float = 0.0            # metres
    altitude: float | None = None
    time: _dt.datetime | None = None

    def distance_to(self, latitude: float, longitude: float) -> float:
        """Metres to another place, in a straight line."""
        from math import asin, cos, radians, sin, sqrt

        a, b = radians(self.latitude), radians(latitude)
        h = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(longitude - self.longitude) / 2) ** 2
        return 2 * 6_371_000 * asin(sqrt(h))


def media_dir() -> Path:
    """Where ``PhoneFile.save()`` puts files: private to the app, gone when it is uninstalled."""
    return (Path(data_dir()) / "media").resolve()


# --------------------------------------------------------------------------
# Asking the phone
# --------------------------------------------------------------------------

def ask(request: Any, method: str, args: dict[str, Any], done: Callable[[Any], None],
        error: Callable[[PhoneError], Any] | None) -> None:
    """One question to the phone; ``done(value)`` or ``error(PhoneError)`` runs on the UI when it answers."""
    page = request.page
    app = request.app

    def failed(exc: PhoneError) -> None:
        if error is not None:
            error(exc)
        else:
            app.toast(exc.message)

    if isinstance(getattr(page, "phone_answers", None), dict):            # mobix.test: the answers a test put there
        page.actions.append((method, args))
        if method in page.phone_answers:
            answer = page.phone_answers[method]
            failed(answer) if isinstance(answer, PhoneError) else done(answer)
        return
    session = getattr(page, "_session", None)
    if session is None or not hasattr(session, "ask_phone"):
        return failed(PhoneError("unsupported"))
    if page.platform == "android":
        return session.ask_phone(method, args, done, lambda code, detail: failed(PhoneError(code, detail)))
    preview = PREVIEW[method]
    if method in ("camera", "pick"):              # a dialog on this computer: may stay open for long
        app.background(lambda: preview(request, args), done,
                       lambda exc: failed(exc if isinstance(exc, PhoneError) else PhoneError("failed", str(exc))))
    else:
        try:
            value = preview(request, args)
        except PhoneError as exc:
            return failed(exc)
        done(value)


def as_files(value: Any) -> list[PhoneFile]:
    return [f if isinstance(f, PhoneFile) else
            PhoneFile(f["path"], f.get("name") or "file", f.get("mime") or "", f.get("size") or 0) for f in value or []]


def as_location(value: Any) -> Location:
    if isinstance(value, Location):
        return value
    if isinstance(value, (tuple, list)):
        return Location(*value)
    t = value.get("time")
    return Location(value["latitude"], value["longitude"], value.get("accuracy") or 0.0, value.get("altitude"),
                    _dt.datetime.fromtimestamp(t / 1000) if t else None)


def notification(title: str, text: str, at: Any, every: str | None, id: int | None, route: str | None,
                 channel: str | None) -> dict[str, Any]:
    if every not in (None, "hour", "day", "week"):
        raise ValueError("notify(every=...) takes 'hour', 'day' or 'week'")
    if isinstance(at, _dt.timedelta):
        at = _dt.datetime.now() + at
    elif isinstance(at, _dt.time):                # the next time the clock shows it
        now = _dt.datetime.now()
        at = _dt.datetime.combine(now.date(), at)
        if at <= now:
            at += _dt.timedelta(days=1)
    if every and at is None:
        raise ValueError("notify(every=...) needs at=, the first time")
    if id is not None and not 0 <= int(id) < 2 ** 31:
        raise ValueError("notify(id=...) is a whole number from 0 to 2147483647")
    return {"id": random.randrange(1, 2 ** 31) if id is None else int(id), "title": str(title), "text": str(text or ""),
            "at": int(at.timestamp() * 1000) if at is not None else None, "every": every, "route": route,
            "channel": channel}


# --------------------------------------------------------------------------
# The preview window on a computer
# --------------------------------------------------------------------------

def _dialog(title: str, types: list[str], many: bool) -> list[str]:
    """The system's own file dialog, without tkinter or another package. Blocks until it is closed."""
    exts = sorted({e for t in types for e in _extensions(t)})
    env = dict(os.environ, MOBIX_DIALOG_TITLE=title)
    if sys.platform == "win32":
        mask = ";".join(f"*{e}" for e in exts)
        env["MOBIX_DIALOG_FILTER"] = (f"{title}|{mask}|" if mask else "") + "*.*|*.*"
        script = ("Add-Type -AssemblyName System.Windows.Forms;"
                  "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                  "$d=New-Object System.Windows.Forms.OpenFileDialog;$d.Title=$env:MOBIX_DIALOG_TITLE;"
                  f"$d.Filter=$env:MOBIX_DIALOG_FILTER;$d.Multiselect=${'true' if many else 'false'};"
                  "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
                  "if($d.ShowDialog($o) -eq 'OK'){$d.FileNames -join \"`n\"}")
        cmd = ["powershell", "-NoProfile", "-STA", "-Command", script]
    elif sys.platform == "darwin":
        kinds = "of type {" + ", ".join(f'"{e[1:]}"' for e in exts) + "} " if exts else ""
        script = (f'set r to choose file with prompt (system attribute "MOBIX_DIALOG_TITLE") {kinds}'
                  + ("with multiple selections allowed\nset o to \"\"\nrepeat with f in r\nset o to o & POSIX path of f & linefeed\n"
                     "end repeat\nreturn o" if many else "\nreturn POSIX path of r"))
        cmd = ["osascript", "-e", script]
    elif shutil.which("zenity"):
        cmd = ["zenity", "--file-selection", f"--title={title}", "--separator=\n", *(["--multiple"] if many else []),
               *([f"--file-filter={' '.join('*' + e for e in exts)}"] if exts else [])]
    elif shutil.which("kdialog"):
        cmd = ["kdialog", "--getopenfilename", os.getcwd(), " ".join("*" + e for e in exts) or "*", "--title", title,
               *(["--multiple", "--separate-output"] if many else [])]
    else:
        raise PhoneError("failed", "The preview needs zenity or kdialog to choose a file on Linux")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return [line for line in r.stdout.splitlines() if line.strip() and os.path.isfile(line.strip())]


def _extensions(mime: str) -> list[str]:
    known = {"image/*": [".jpg", ".jpeg", ".png", ".webp", ".gif"], "video/*": [".mp4", ".webm", ".mov", ".mkv"],
             "audio/*": [".mp3", ".m4a", ".ogg", ".wav"]}
    return known.get(mime) or mimetypes.guess_all_extensions(mime)


def _preview_pick(request: Any, args: dict[str, Any], title: str = "Choose a file") -> list[PhoneFile]:
    paths = _dialog(title, args.get("types") or [], bool(args.get("multiple")))
    out = []
    for p in paths:
        copy = Path(tempfile.mkdtemp(prefix="mobix-")) / os.path.basename(p)     # like on the phone: a copy
        shutil.copyfile(p, copy)
        out.append(PhoneFile(str(copy), copy.name, mimetypes.guess_type(p)[0] or "", copy.stat().st_size))
    return out


def _preview_camera(request: Any, args: dict[str, Any]) -> list[PhoneFile]:
    video = args.get("video")
    return _preview_pick(request, {"types": ["video/*" if video else "image/*"]},
                         f"No camera in the preview: choose a {'video' if video else 'photo'} instead")


def _preview_location(request: Any, args: dict[str, Any]) -> Location:
    lat, lon = settings.PREVIEW_LOCATION
    return Location(lat, lon, 10.0, None, _dt.datetime.now())


_timers: dict[int, Any] = {}


def _preview_notify(request: Any, item: dict[str, Any]) -> int:
    import threading
    import time

    app = request.app
    from . import _ft as ft

    def show() -> None:
        async def on_ui() -> None:
            text = f"🔔 {item['title']}" + (f"\n{item['text']}" if item["text"] else "")
            bar = ft.SnackBar(ft.Text(text), duration=5000)
            if item["route"]:
                bar.action = gettext("Open")
                bar.on_action = lambda e: app.navigate(item["route"])
            app.page.show_dialog(bar)
        app.page.run_task(on_ui)

    def later(at: float) -> None:
        def fire() -> None:
            show()
            step = {"hour": 3600, "day": 86400, "week": 7 * 86400}.get(item["every"] or "")
            if step:
                later(at + step)
        t = threading.Timer(max(0.0, at - time.time()), fire)
        t.daemon = True
        _timers[item["id"]] = t
        t.start()

    _preview_cancel(request, {"id": item["id"]})
    later(item["at"] / 1000) if item["at"] is not None else show()
    return item["id"]


def _preview_cancel(request: Any, args: dict[str, Any]) -> bool:
    for key in [args["id"]] if args.get("id") is not None else list(_timers):
        t = _timers.pop(key, None)
        if t is not None:
            t.cancel()
    return True


def _preview_push(request: Any, args: dict[str, Any]) -> str:
    raise PhoneError("no_push")


PREVIEW: dict[str, Callable[[Any, dict[str, Any]], Any]] = {
    "camera": _preview_camera, "pick": _preview_pick, "location": _preview_location, "notify": _preview_notify,
    "cancel_notification": _preview_cancel, "app_settings": lambda request, args: True,
    "push_register": _preview_push, "push_unregister": lambda request, args: True,
}

__all__ = ["PhoneFile", "Location", "PhoneError", "android_permissions", "media_dir", "PERMISSIONS"]
