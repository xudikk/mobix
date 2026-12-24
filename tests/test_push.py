"""Push notifications: a real Django server, a Firebase that is played here, and the app's side. Nothing goes to Google.

Sending needs ``cryptography`` (pip install "mobix[push]"); without it those tests are skipped.
"""
import base64
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from mobix import db, phone, push, storage, sync
from mobix.conf import settings
from mobix.phone import PhoneError
from mobix.screens import Request

from .test_sync import nasty  # noqa: F401 (fixture)

ANDROID = Path(__file__).parents[1] / "mobix/client/android/app"


class Firebase:
    """Google's two addresses, as far as ``send()`` uses them. ``script``: what to do instead, one per message."""

    def __init__(self, public_key):
        self.key, self.messages, self.logins, self.script, self.valid = public_key, [], 0, [], set()
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                status, answer, headers = outer.login(body) if self.path == "/token" else outer.message(self, body)
                if status is None:
                    return self.connection.close()
                data = json.dumps(answer).encode()
                self.send_response(status)
                for k, v in {**headers, "Content-Length": len(data)}.items():
                    self.send_header(k, str(v))
                self.end_headers()
                self.wfile.write(data)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def login(self, body):
        from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
        from cryptography.hazmat.primitives.hashes import SHA256

        form = parse_qs(body.decode())
        head, claims, signature = form["assertion"][0].split(".")
        raw = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))  # noqa: E731
        self.key.verify(raw(signature), f"{head}.{claims}".encode(), PKCS1v15(), SHA256())      # raises when wrong
        claims = json.loads(raw(claims))
        assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
        assert json.loads(raw(head)) == {"alg": "RS256", "typ": "JWT"}
        assert claims["aud"] == self.url + "/token" and claims["iss"] == "shop@example"
        assert claims["exp"] - claims["iat"] <= 3600 and claims["scope"].endswith("/auth/firebase.messaging")
        self.logins += 1
        self.valid = {f"token-{self.logins}"}
        return 200, {"access_token": f"token-{self.logins}", "expires_in": 3600, "token_type": "Bearer"}, {}

    def message(self, handler, body):
        assert handler.path == "/v1/projects/shop-1/messages:send"
        if handler.headers["Authorization"][7:] not in self.valid:
            return 401, {"error": {"status": "UNAUTHENTICATED"}}, {}
        act = self.script.pop(0) if self.script else 200
        if act in (200, "lost"):
            self.messages.append(json.loads(body)["message"])
        if act == "lost":                                       # taken, but the answer never arrives
            return None, None, None
        if isinstance(act, tuple):
            return (*act, {})[:3]
        return act, {"name": "projects/shop-1/messages/1"} if act == 200 else {"error": {"status": "UNAVAILABLE"}}, {}


def refusal(status, code):
    return status, {"error": {"code": status, "status": "X", "message": "no", "details": [
        {"@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError", "errorCode": code}]}}


@pytest.fixture(scope="session")
def rsa_key():
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives.asymmetric import rsa

    return rsa.generate_private_key(public_exponent=65537, key_size=2048)      # made here, for this run only


@pytest.fixture
def firebase(django_server, rsa_key, monkeypatch):
    from cryptography.hazmat.primitives import serialization as s
    from django.conf import settings as dj

    from mobix.contrib.push import fcm
    from mobix.contrib.push.models import Device

    fake = Firebase(rsa_key.public_key())
    pem = rsa_key.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()).decode()
    dj.MOBIX_PUSH = {"URL": fake.url, "CREDENTIALS": {"client_email": "shop@example", "project_id": "shop-1",
                                                      "token_uri": fake.url + "/token", "private_key": pem}}
    monkeypatch.setattr(fcm, "PAUSE", 0.01)
    Device.objects.all().delete()
    yield fake
    Device.objects.all().delete()
    del dj.MOBIX_PUSH
    fake.server.shutdown()


@pytest.fixture
def ali(django_server):
    from django.contrib.auth.models import User

    return User.objects.get(username="ali")


def device(user, fid):
    from mobix.contrib.push.models import Device

    return Device.objects.create(user=user, fid=fid)


def fids():
    from mobix.contrib.push.models import Device

    return sorted(Device.objects.values_list("fid", flat=True))


# ------------------------------------------------------------------ the server sends
def test_send(firebase, ali):
    from mobix.contrib.push import send

    device(ali, "phone-one")
    device(ali, "phone-two")
    r = send(ali, "Order ready", "Table 4", route="/orders/4", key="order-4", ttl=600)
    assert r and (r.sent, r.removed, r.failed) == (2, 0, [])
    assert sorted(m["fid"] for m in firebase.messages) == ["phone-one", "phone-two"]
    m = firebase.messages[0]
    assert m["data"] == {"mobix_id": r.id, "title": "Order ready", "text": "Table 4", "route": "/orders/4", "key": "order-4"}
    assert m["android"] == {"priority": "HIGH", "ttl": "600s"} and "notification" not in m
    assert send(type(ali).objects.filter(username="ali"), "Again").sent == 2 and firebase.logins == 1
    assert send([ali, *ali.mobix_devices.all()], "Each phone once").sent == 2
    assert send(type(ali).objects.none(), "Nobody").sent == 0
    with pytest.raises(ValueError):
        send(ali, "x", route="https://evil.example")


def test_firebase_is_down_for_a_moment(firebase, ali):
    from mobix.contrib.push import send

    device(ali, "phone-one")
    firebase.script = [503, 500]
    assert send(ali, "x").sent == 1 and len(firebase.messages) == 1


def test_firebase_stays_down_and_the_rest_is_sent_later(firebase, ali):
    from mobix.contrib.push import send

    device(ali, "phone-one")
    firebase.script = [503] * 3
    r = send(ali, "x")
    assert not r and r.sent == 0 and "503" in r.failed[0][1] and fids() == ["phone-one"]
    later = send(r.unsent, "x", id=r.id)
    assert later.sent == 1 and firebase.messages[0]["data"]["mobix_id"] == r.id


def test_no_internet_on_the_server(firebase, ali):
    from mobix.contrib.push import send

    device(ali, "phone-one")
    firebase.server.shutdown()
    firebase.server.server_close()
    r = send(ali, "x")
    assert not r and "can't be reached" in r.failed[0][1] and fids() == ["phone-one"]


def test_a_lost_answer_is_sent_again_with_the_same_id(firebase, ali):
    """The phone shows an id once (Notifications.push in Notifications.kt)."""
    from mobix.contrib.push import send

    device(ali, "phone-one")
    firebase.script = ["lost"]
    r = send(ali, "x")
    assert r.sent == 1 and [m["data"]["mobix_id"] for m in firebase.messages] == [r.id, r.id]


def test_refusals(firebase, ali):
    from mobix.contrib.push import send

    device(ali, "phone-gone")
    firebase.script = [refusal(404, "UNREGISTERED")]
    r = send(ali, "x")
    assert r and r.removed == 1 and fids() == []                   # uninstalled
    device(ali, "phone-one")
    for status, code in ((403, "SENDER_ID_MISMATCH"), (400, "INVALID_ARGUMENT")):
        firebase.script = [refusal(status, code)]
        assert send(ali, "x").failed[0][1] == code and fids() == ["phone-one"]
    firebase.script = [(404, {"error": {"status": "NOT_FOUND", "message": "no such project"}})]
    assert "no such project" in send(ali, "x").failed[0][1] and fids() == ["phone-one"]
    firebase.script = [(429, {}), 200]                             # over the limit: a minute at least
    assert "429" in send(ali, "x").failed[0][1] and firebase.script == [200]
    firebase.script = [(429, {}, {"Retry-After": "0"})]
    assert send(ali, "x").sent == 1


def test_an_access_token_that_is_no_longer_taken(firebase, ali):
    from mobix.contrib.push import send

    device(ali, "phone-one")
    assert send(ali, "x")
    firebase.valid = set()
    assert send(ali, "x").sent == 1 and firebase.logins == 2


def test_wrong_settings_say_so(firebase, ali, monkeypatch, tmp_path):
    from django.conf import settings as dj

    from mobix.contrib.push import PushError, send

    device(ali, "phone-one")
    good = dj.MOBIX_PUSH
    for options, words in (({}, "CREDENTIALS"), ({"CREDENTIALS": str(tmp_path / "no.json")}, "can't be read"),
                           ({"CREDENTIALS": {"project_info": {}}}, "google-services.json"),
                           ({"CREDENTIALS": {**good["CREDENTIALS"], "private_key": "x"}}, "private key")):
        dj.MOBIX_PUSH = options
        with pytest.raises(PushError, match=words):
            send(ali, "x")
    dj.MOBIX_PUSH = good
    monkeypatch.setattr(firebase, "login", lambda body: (400, {"error": "invalid_grant"}, {}))
    with pytest.raises(PushError, match="invalid_grant"):
        send(ali, "x")


def test_the_migration_fits_the_model(django_server):
    from django.core.management import call_command

    call_command("makemigrations", "mobix_push", check=True, dry_run=True, verbosity=0)


def test_only_this_persons_phones(django_server, ali):
    from django.contrib.auth.models import User

    from mobix import http
    from mobix.contrib.push.models import Device

    Device.objects.all().delete()
    vali, _ = User.objects.get_or_create(username="vali")
    device(vali, "phone-vali")
    url = django_server.url + "push/"
    api = http.Client(headers={"Authorization": f"Token {django_server.token}"}, allow_http=True)
    assert api.post(url, json={"fid": "phone-vali", "on": False}).status == 204 and fids() == ["phone-vali"]
    for wrong in ({}, {"fid": 5}, {"fid": "a b c d e f g"}, {"fid": "x" * 300}, ["phone-one"]):
        assert api.post(url, json=wrong).status == 400
    assert http.Client(allow_http=True).post(url, json={"fid": "phone-one"}).status == 401
    Device.objects.all().delete()


# ------------------------------------------------------------------ the app
class Android:
    """A page on a phone: Android's answers come from ``answers``, work in the background is done at once."""

    platform = "android"

    def __init__(self, **answers):
        self.answers, self.asked, self.toasts = answers, [], []
        self._session = self.page = self

    def ask_phone(self, method, args, done, error):
        self.asked.append(method)
        answer = self.answers.get(method, True)
        error(answer.code, answer.detail) if isinstance(answer, PhoneError) else done(answer)

    def background(self, work, then=None, error=None):
        then(work())

    def _call_ui(self, fn, arg):
        fn(arg)

    def toast(self, text):
        self.toasts.append(text)


@pytest.fixture
def app(monkeypatch):
    db.connection.use(":memory:")
    monkeypatch.setattr(push, "FIRST_PAUSE", 0.05)

    def make(**answers):
        a = Android(**{"push_register": "phone-one", "push_id": "phone-one", **answers})
        return a, Request(a, "/", {}, {})
    yield make
    push._turn += 1                       # nothing goes on after the test
    settings._overrides.pop("PUSH_URL", None)
    db.connection.close()


def wait(condition, seconds=5):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        time.sleep(0.02)
    return condition()


def test_from_login_to_the_phone_and_out_again(django_server, firebase, ali, app):
    from django.contrib.auth.models import User
    from rest_framework.authtoken.models import Token

    from mobix.contrib.push import send

    settings.configure(PUSH_URL=django_server.url + "push/")
    android, request = app()
    done, errors = [], []
    push.register(request, on_done=lambda: done.append(1), on_error=errors.append)
    assert not done and errors[0].code == "failed" and fids() == []      # nobody is logged in: your server says no
    sync.login(django_server.token)
    push.register(request, on_done=lambda: done.append(1))
    push.register(request, on_done=lambda: done.append(1))               # twice is once
    assert done == [1, 1] and fids() == ["phone-one"] and push.is_registered()
    assert send(ali, "Hello", route="/orders/4").sent == 1 and firebase.messages[0]["fid"] == "phone-one"

    vali, _ = User.objects.get_or_create(username="vali")                # the next person on the same phone
    sync.login(Token.objects.get_or_create(user=vali)[0].key)
    push.register(request)
    assert send(ali, "Not for Vali's eyes").sent == 0 and send(vali, "x").sent == 1
    push.unregister(request)
    assert fids() == [] and not push.is_registered() and android.asked[-1] == "push_unregister"


def test_your_server_is_down_while_registering(nasty, app):  # noqa: F811
    settings.configure(PUSH_URL=nasty.url + "push/")
    android, request = app()
    done = []
    nasty.script = [503, "lost"]
    push.register(request, on_done=lambda: done.append(1))
    assert not done and push.is_registered()
    assert wait(lambda: done) and len(nasty.requests) == 3 and not android.toasts
    assert nasty.requests[-1][2] == {"fid": "phone-one", "on": True}
    push.start(android)                                                  # opened again: your server has it
    assert len(nasty.requests) == 3
    android.answers["push_id"] = "phone-new"                             # Firebase gave it another address
    push.start(android)
    assert nasty.requests[-1][2]["fid"] == "phone-new" and storage.get("mobix.push")["sent"] == "phone-new"


def test_logging_out_without_internet(nasty, app):  # noqa: F811
    settings.configure(PUSH_URL=nasty.url + "push/")
    android, request = app()
    nasty.script = [503, 503]
    push.register(request)                                               # waits for its next try...
    push.unregister(request)                                             # ...which must not come any more
    n = len(nasty.requests)
    time.sleep(0.3)
    assert len(nasty.requests) == n and not push.is_registered() and "push_unregister" in android.asked


def test_what_can_go_wrong_on_the_phone(nasty, app):  # noqa: F811
    android, request = app(push_register=PhoneError("denied", "notifications"))
    with pytest.raises(ValueError, match="PUSH_URL"):
        push.register(request)
    settings.configure(PUSH_URL=nasty.url)
    errors = []
    push.register(request, on_error=errors.append)
    assert errors[0].code == "denied" and not push.is_registered() and not nasty.requests
    android.platform = "windows"                                         # the preview window
    push.register(request, on_error=errors.append)
    assert errors[1].code == "no_push" and "google-services.json" in str(errors[1])
    push.start(android)
    android.platform = "android"
    android.answers["push_register"] = "phone-one"
    nasty.script = [403]
    push.register(request, on_error=errors.append)
    assert errors[2].code == "failed" and not nasty.script


# ------------------------------------------------------------------ the build
SERVICES = {"project_info": {"project_number": "123", "project_id": "shop-1"}, "client": [
    {"client_info": {"mobilesdk_app_id": "1:123:android:ab", "android_client_info": {"package_name": "uz.shop"}},
     "api_key": [{"current_key": "made-up<&"}]}]}


def test_firebase_only_in_apps_that_want_it(tmp_path, monkeypatch):
    from xml.etree import ElementTree

    from mobix import build_native as bn
    from mobix.build import BuildError

    client, project = tmp_path / "client", tmp_path / "app"
    project.mkdir()
    monkeypatch.setenv("MOBIX_PROJECT_DIR", str(project))
    monkeypatch.setitem(settings._overrides, "APP_ID", "uz.shop")
    res = client / "android/app/src/main/res/values/mobix_push.xml"
    manifest = client / "android/app/src/release/AndroidManifest.xml"
    assert bn.stage_push(project, client) is False and not res.exists()
    bn.stage_permissions(client)
    assert "PushService" not in manifest.read_text()
    before = bn.shell_key(["arm64-v8a"], False)

    monkeypatch.setitem(settings._overrides, "PUSH_URL", "https://example.com/api/push/")
    with pytest.raises(BuildError, match="google-services.json is missing"):
        bn.push_values(project)
    services = project / "google-services.json"
    services.write_text("{}")
    with pytest.raises(BuildError, match="can't be read"):
        bn.push_values(project)
    services.write_text(json.dumps(SERVICES).replace("uz.shop", "uz.other"))
    with pytest.raises(BuildError, match="uz.other"):
        bn.push_values(project)
    services.write_text(json.dumps(SERVICES))
    assert bn.stage_push(project, client) is True
    values = {e.get("name"): e.text for e in ElementTree.parse(res).getroot()}
    assert values == {"google_app_id": "1:123:android:ab", "google_api_key": "made-up<&", "gcm_defaultSenderId": "123",
                      "project_id": "shop-1"}
    bn.stage_permissions(client)
    root = ElementTree.parse(manifest).getroot()
    assert root.find("application/service") is not None and "POST_NOTIFICATIONS" in manifest.read_text()
    assert bn.shell_key(["arm64-v8a"], False) != before                  # needs a full build
    monkeypatch.setitem(settings._overrides, "PUSH_URL", "")
    assert bn.stage_push(project, client) is False and not res.exists()


def test_the_servers_key_never_gets_into_an_app(tmp_path):
    import zipfile

    from mobix import build_native as bn
    from mobix.build import BuildError

    (tmp_path / "google-services.json").write_text("{}")
    assert bn.server_keys(tmp_path) == []
    with zipfile.ZipFile(tmp_path / "app.zip", "w") as z:
        bn._zip_tree(z, tmp_path, "")
    assert "google-services.json" not in zipfile.ZipFile(tmp_path / "app.zip").namelist()
    (tmp_path / "firebase.json").write_text('{"type": "service_account", "private_key": "x"}')
    with pytest.raises(BuildError, match="firebase.json is a private key"):
        bn.build_native(tmp_path)


def test_the_servers_part_stays_out_of_the_apk(project, tmp_path, monkeypatch):
    import zipfile

    from mobix import build_native as bn

    monkeypatch.setattr(bn, "install_packages", lambda work, deps: work.mkdir(parents=True, exist_ok=True))
    out = tmp_path / "app.zip"
    bn.stage_app(project, tmp_path / "client", out=out)
    names = zipfile.ZipFile(out).namelist()
    assert "mobix/push.py" in names and not any(n.startswith("mobix/contrib") for n in names)


def test_kotlin_and_python_mean_the_same():
    from mobix.contrib.push import fcm

    main = ANDROID / "src/main/kotlin/uz/neocoder/mobix_client"
    values = Path(fcm.__file__).read_text(encoding="utf-8").split("values = {")[1].split("}")[0]
    read = re.findall(r'data\["(\w+)"\]', (main / "Notifications.kt").read_text(encoding="utf-8"))
    assert set(re.findall(r'"(\w+)":', values)) == set(read) == {"mobix_id", "title", "text", "route", "key", "channel"}
    asked = set(re.findall(r'"(push_\w+)"', Path(push.__file__).read_text(encoding="utf-8")))
    assert asked == set(re.findall(r'"(push_\w+)" ->', (main / "Phone.kt").read_text(encoding="utf-8")))
    assert asked - {"push_id"} <= set(phone.PREVIEW)
    for kind in ("push", "nopush"):
        text = (ANDROID / f"src/{kind}/kotlin/uz/neocoder/mobix_client/Push.kt").read_text(encoding="utf-8")
        assert "object Push" in text and ("firebase.messaging" in text) == (kind == "push")
