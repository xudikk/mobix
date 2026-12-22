"""Camera, files, location and notifications: what Python asks the phone, and what it does with the answers."""
import datetime as dt
import os
import zlib
from pathlib import Path

import pytest

from mobix import _ft, phone
from mobix.conf import settings
from mobix.phone import PhoneError, PhoneFile
from mobix.render.page import Session
from mobix.render.wire import decode
from mobix.screens import Request

native = pytest.mark.skipif(_ft.RENDERER != "native", reason="Mobix's own client only")


class App:
    def __init__(self, page):
        self.page, self.toasts = page, []

    def toast(self, text):
        self.toasts.append(text)

    def background(self, work, then=None, error=None):
        try:
            value = work()
        except Exception as exc:
            return error(exc)
        then(value)


def connected(**hello):
    sent = []
    s = Session(lambda data: sent.append(decode(data[4:])), None, {"platform": "android", "phone": True, **hello})
    app = App(s.page)
    return s, app, Request(app, "/", {}, {}), sent


def last_call(sent):
    msg = [m for m in sent if m[0] == "c"][-1]
    assert msg[1:3] == [1, "phone"]
    return msg[3]


@native
def test_a_photo_comes_back_and_is_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("MOBIX_DATA_DIR", str(tmp_path / "data"))
    s, app, request, sent = connected()
    got = []
    request.take_photo(got.append)
    ask = last_call(sent)
    assert ask["method"] == "camera" and ask["args"] == {"max_size": 2048}
    src = tmp_path / "photo.jpg"
    src.write_bytes(b"jpeg")
    s.handle(["e", 1, "phone_result", {"call": ask["call"], "value": [
        {"path": str(src), "name": "photo.jpg", "mime": "image/jpeg", "size": 4}]}])
    assert got[0].read() == b"jpeg"
    first, second = got[0].save("photos"), got[0].save("photos")
    assert first != second and Path(second).read_bytes() == b"jpeg"
    assert Path(first).parent == tmp_path.resolve() / "data" / "media" / "photos"
    with pytest.raises(ValueError):
        got[0].save("../../elsewhere")
    s.handle(["e", 1, "phone_result", {"call": ask["call"], "value": []}])      # an answer nobody waits for
    request.take_photo(got.append)
    s.handle(["e", 1, "phone_result", {"call": last_call(sent)["call"], "value": []}])       # went back
    assert len(got) == 1 and not app.toasts


@native
def test_files_from_a_phone_over_wifi(tmp_path, monkeypatch):
    monkeypatch.setenv("MOBIX_DATA_DIR", str(tmp_path / "data"))
    s, app, request, sent = connected(remote=True)
    got = []
    request.pick_file(got.extend, types=["text/csv"], multiple=True)
    call = last_call(sent)["call"]
    s.handle(["f", 99, 0, b"nobody asked"])
    s.handle(["f", call, 0, b"one,"])
    s.handle(["f", call, 0, b"two"])
    s.handle(["f", call, 1, b"x"])
    s.handle(["e", 1, "phone_result", {"call": call, "value": [
        {"path": None, "name": "../../evil.csv", "mime": "text/csv", "size": 7}, {"path": None, "name": "b.csv", "size": 1}]}])
    assert [f.read() for f in got] == [b"one,two", b"x"]
    assert os.path.basename(got[0].path) == "evil.csv"
    kept = got[0].save()
    assert s.asset_bytes(kept) == b"one,two"             # ui.Image of a kept photo, in the preview on the phone
    secret = tmp_path / "secret"
    secret.write_text("no")
    assert s.asset_bytes(str(secret)) is None
    assert s.asset_bytes(str(tmp_path / "data" / "media" / ".." / "db.sqlite3")) is None


@native
def test_errors_reach_the_person_or_the_app():
    s, app, request, sent = connected()
    request.get_location(lambda here: pytest.fail("no"))
    s.handle(["e", 1, "phone_result", {"call": last_call(sent)["call"], "error": "denied", "message": "location"}])
    assert "location" in app.toasts[0]
    errors = []
    request.get_location(lambda here: None, on_error=errors.append)
    s.handle(["e", 1, "phone_result", {"call": last_call(sent)["call"], "error": "undeclared", "message": "location"}])
    assert errors[0].code == "undeclared" and "ANDROID_PERMISSIONS" in str(errors[0])
    old = Session(lambda d: None, None, {"platform": "android"})       # Mobix Preview 0.8
    app = App(old.page)
    Request(app, "/", {}, {}).get_location(lambda here: None)
    assert app.toasts


@native
def test_location():
    s, app, request, sent = connected()
    got = []
    request.get_location(got.append, precise=False, timeout=5)
    ask = last_call(sent)
    assert ask["args"] == {"precise": False, "timeout": 5000}
    s.handle(["e", 1, "phone_result", {"call": ask["call"], "value": {
        "latitude": 41.3111, "longitude": 69.2797, "accuracy": 12.0, "altitude": None, "time": 1798000000000}}])
    assert got[0].latitude == 41.3111 and got[0].time.year == 2026
    assert round(phone.Location(0, 0).distance_to(0, 1)) == 111_195        # a degree on the equator


@native
def test_notifications():
    s, app, request, sent = connected()
    number = request.notify("Tea", "is ready", at=dt.timedelta(minutes=5), route="/timer")
    args = last_call(sent)["args"]
    assert args["id"] == number and args["route"] == "/timer"
    assert abs(args["at"] / 1000 - dt.datetime.now().timestamp() - 300) < 3
    request.notify("Morning", at=dt.time(7, 30), every="day", id=7)
    args = last_call(sent)["args"]
    at = dt.datetime.fromtimestamp(args["at"] / 1000)
    assert (at.hour, at.minute, args["id"]) == (7, 30, 7) and at > dt.datetime.now()
    request.cancel_notification(7)
    assert last_call(sent)["method"] == "cancel_notification"
    for wrong in ({"every": "day"}, {"every": "minute", "at": dt.time(1)}, {"id": -1}):
        with pytest.raises(ValueError):
            request.notify("x", **wrong)


@native
def test_a_tapped_notification_opens_its_screen(project):
    from mobix.app import MobixApp

    s = Session(lambda d: None, None, {"platform": "android", "phone": True, "route": "/notes/1"})
    s.page.assets_dir = "assets"
    app = MobixApp(s.page)
    app.start()
    assert [r.url for r, _ in app.stack] == ["/", "/notes/1"]        # Back leads home
    s.handle(["e", 1, "open_route", "/notes/2"])
    assert app.stack[-1][0].url == "/notes/2"
    s.handle(["e", 1, "open_route", "https://evil.example"])
    assert app.stack[-1][0].url == "/notes/2"
    assert Session(lambda d: None, None, {"route": "javascript:x"}).launch_route is None


def test_in_the_preview_window(monkeypatch, tmp_path):
    from mobix.render.page import Session

    s = Session(lambda d: None, None, {"platform": "linux"})
    app = App(s.page)
    request = Request(app, "/", {}, {})
    got = []
    request.get_location(got.append)
    assert (got[0].latitude, got[0].longitude) == settings.PREVIEW_LOCATION
    pic = tmp_path / "a.png"
    pic.write_bytes(b"png")
    monkeypatch.setattr(phone, "_dialog", lambda title, types, many: [str(pic)])
    request.take_photo(got.append)
    assert got[1].read() == b"png" and got[1].path != str(pic) and got[1].mime == "image/png"

    def none(*a):
        raise PhoneError("failed", "no dialog")
    monkeypatch.setattr(phone, "_dialog", none)
    request.pick_image(got.append)
    assert "no dialog" in app.toasts[0]


def test_answers_in_an_apps_own_tests():
    from mobix.test import _Page

    page = _Page()
    request = Request(App(page), "/", {}, {})
    got = []
    request.get_location(got.append)
    assert not got and page.actions[0][0] == "location"
    page.phone_answers["location"] = (41.0, 69.0)
    request.get_location(got.append)
    assert got[0].longitude == 69.0
    page.phone_answers["pick"] = [PhoneFile("/tmp/x.pdf", "x.pdf")]
    request.pick_file(got.append)
    assert got[1].name == "x.pdf"


def test_permissions_and_icon_in_the_apk(tmp_path, monkeypatch):
    from mobix import build_native as bn
    from mobix.build import BuildError
    from mobix.scaffold import make_icon_png

    monkeypatch.setitem(settings._overrides, "ANDROID_PERMISSIONS", ["location", "android.permission.VIBRATE"])
    client = tmp_path / "client"
    bn.stage_permissions(client)
    text = (client / "android/app/src/release/AndroidManifest.xml").read_text()
    assert text.count("<uses-permission") == 3 and "ACCESS_FINE_LOCATION" in text and "VIBRATE" in text
    monkeypatch.setitem(settings._overrides, "ANDROID_PERMISSIONS", ["camra"])
    with pytest.raises(ValueError, match="camra"):
        bn.stage_permissions(client)
    monkeypatch.setitem(settings._overrides, "ANDROID_PERMISSIONS", ['a.b"/><x'])
    with pytest.raises(BuildError):
        bn.stage_permissions(client)
    monkeypatch.setitem(settings._overrides, "ANDROID_PERMISSIONS", [])

    project = tmp_path / "app"
    (project / "assets").mkdir(parents=True)
    monkeypatch.setenv("MOBIX_PROJECT_DIR", str(project))
    res = client / "android/app/src/main/res"
    (res / "mipmap-hdpi").mkdir(parents=True)
    (res / "mipmap-hdpi" / "ic_launcher.png").write_bytes(b"flutter's")
    before = bn.shell_key(["arm64-v8a"], False)
    bn.stage_icon(project, client)
    assert (res / "mipmap-hdpi" / "ic_launcher.png").exists()
    png = make_icon_png(192, ("#102030", "#102030"))
    (project / "assets" / "icon.png").write_bytes(png)
    assert bn.shell_key(["arm64-v8a"], False) != before          # a new icon needs a full build
    bn.stage_icon(project, client)
    assert not (res / "mipmap-hdpi" / "ic_launcher.png").exists()
    assert (res / "mipmap-xxxhdpi" / "ic_launcher.png").read_bytes() == png
    assert "#102030" in (res / "mipmap-anydpi-v26" / "ic_launcher.xml").read_text()
    assert bn._edge_color(b"\x89PNG broken") == "#FFFFFF" and zlib
