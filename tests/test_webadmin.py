"""The admin website: staff-only, CSRF-protected, edits rows through the models."""

import http.client
import re
import threading
import urllib.parse

import pytest

from mobix import auth, db, webadmin
from mobix.app import MobixApp


class Browser:
    def __init__(self, port):
        self.port = port
        self.cookies = {}

    def request(self, method, path, form=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}"}
        if self.cookies:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        body = None
        if form is not None:
            body = urllib.parse.urlencode(form, doseq=True)
            h["Content-Type"] = "application/x-www-form-urlencoded"
            h["Origin"] = f"http://127.0.0.1:{self.port}"
        h.update(headers or {})
        conn.request(method, path, body=body, headers=h)
        r = conn.getresponse()
        text = r.read().decode()
        for value in r.headers.get_all("Set-Cookie") or []:
            name, _, rest = value.partition("=")
            val = rest.split(";")[0]
            if "Max-Age=0" in value:
                self.cookies.pop(name, None)
            else:
                self.cookies[name] = val
        conn.close()
        return r, text

    def csrf(self, html):
        return re.search(r'name="csrf" value="([^"]+)"', html).group(1)

    def login(self, username, password):
        r, page = self.request("GET", "/admin/login/")
        return self.request("POST", "/admin/login/?next=/admin/",
                            {"username": username, "password": password, "csrf": self.csrf(page)})


@pytest.fixture
def server(project, fake_page):
    MobixApp(fake_page)  # loads settings, models and admin registrations like runserver does
    srv = webadmin.make_server(port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    webadmin._sessions.clear()


def test_login_is_staff_only(server):
    b = Browser(server)
    r, _ = b.request("GET", "/admin/")
    assert r.status == 303 and r.headers["Location"].startswith("/admin/login/")
    auth.create_user("bob", "tea-garden-42")
    r, page = b.login("bob", "tea-garden-42")
    assert r.status == 401 and "can&#x27;t open the admin" in page
    auth.create_user("boss", "tea-garden-42", is_staff=True)
    r, page = b.login("boss", "wrong-password")
    assert r.status == 401 and "Wrong username or password." in page
    r, _ = b.login("boss", "tea-garden-42")
    assert r.status == 303 and any(k.startswith("mobix_admin_") for k in b.cookies)
    r, page = b.request("GET", "/admin/")
    assert r.status == 200 and "Note" in page and "User" in page
    for header in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options"):
        assert r.headers[header]
    assert "<script" not in page


def test_host_and_csrf_checks(server):
    auth.create_user("boss", "tea-garden-42", is_staff=True)
    b = Browser(server)
    r, _ = b.request("GET", "/admin/login/", headers={"Host": "evil.example:80"})
    assert r.status == 400  # DNS rebinding: only 127.0.0.1 / localhost
    b.login("boss", "tea-garden-42")
    r, _ = b.request("POST", "/admin/notes_note/add/", {"title": "x", "csrf": "forged"})
    assert r.status == 403
    r, page = b.request("GET", "/admin/notes_note/add/")
    r, _ = b.request("POST", "/admin/notes_note/add/", {"title": "x", "csrf": b.csrf(page)},
                     headers={"Origin": "http://evil.example"})
    assert r.status == 403
    assert db.registry["notes_note"].objects.count() == 0


def test_add_search_edit_delete(server):
    from notes import models

    auth.create_user("boss", "tea-garden-42", is_staff=True)
    b = Browser(server)
    b.login("boss", "tea-garden-42")
    r, page = b.request("GET", "/admin/notes_note/add/")
    token = b.csrf(page)
    r, page = b.request("POST", "/admin/notes_note/add/", {"title": "", "csrf": token})
    assert r.status == 400 and "This field is required." in page  # validation shown, nothing saved
    r, _ = b.request("POST", "/admin/notes_note/add/", {"title": "Milk <b>", "body": "2 litres", "done": "on",
                                                  "csrf": token})
    assert r.status == 303
    models.Note.objects.create(title="Bread")
    note = models.Note.objects.get(title="Milk <b>")
    assert note.done is True and note.body == "2 litres"
    r, page = b.request("GET", "/admin/notes_note/?q=milk")
    assert "Milk &lt;b&gt;" in page and "Bread" not in page  # searched and escaped
    r, page = b.request("GET", "/admin/notes_note/?done=1")
    assert "Milk" in page and "Bread" not in page  # list filter
    r, _ = b.request("POST", f"/admin/notes_note/{note.pk}/", {"title": "Oat milk", "csrf": token})
    note = models.Note.objects.get(pk=note.pk)
    assert note.title == "Oat milk" and note.done is False  # unticked box = False
    r, page = b.request("GET", f"/admin/notes_note/{note.pk}/delete/")
    assert "Delete this row?" in page
    r, _ = b.request("POST", f"/admin/notes_note/{note.pk}/delete/", {"csrf": token})
    assert r.status == 303 and not models.Note.objects.filter(pk=note.pk).exists()


def test_user_admin_never_shows_passwords(server):
    boss = auth.create_user("boss", "tea-garden-42", is_staff=True)
    other = auth.create_user("ali", "tea-garden-42")
    b = Browser(server)
    b.login("boss", "tea-garden-42")
    r, page = b.request("GET", f"/admin/auth_user/{other.pk}/")
    assert 'name="password"' not in page and other.password not in page and "scrypt" not in page
    r, _ = b.request("POST", f"/admin/auth_user/{other.pk}/",
                     {"username": "ali", "email": "", "is_active": "on", "is_staff": "on",
                      "new_password": "fresh-orchard-77", "csrf": b.csrf(page)})
    assert r.status == 303
    ali = auth.User.objects.get(pk=other.pk)
    assert ali.is_staff and ali.check_password("fresh-orchard-77")
    r, page = b.request("POST", f"/admin/auth_user/{boss.pk}/delete/", {"csrf": b.csrf(page)})
    assert r.status == 400  # can't delete yourself
    r, _ = b.request("POST", "/admin/logout/", {"csrf": b.csrf(page)})
    r, _ = b.request("GET", "/admin/")
    assert r.status == 303  # signed out


def test_admin_command_needs_the_apps(project, capsys, monkeypatch):
    from mobix.cli import main
    settings_py = project / "mysite" / "settings.py"
    text = settings_py.read_text()
    start = text.index("INSTALLED_APPS = [")
    end = text.index("]", start) + 1
    settings_py.write_text(text[:start] + "INSTALLED_APPS = []" + text[end:])
    assert main(["admin"]) == 1
    assert "INSTALLED_APPS" in capsys.readouterr().out


def test_runserver_phone_mode(project, monkeypatch, capsys):
    import mobix.app
    from mobix.cli import main

    started = {}
    monkeypatch.setattr(mobix.app, "run", lambda dev: started.update(dev=dev))
    monkeypatch.setattr("mobix.webadmin.start_in_background", lambda port: f"http://127.0.0.1:{port}/admin/")
    monkeypatch.setattr("mobix.render.server.client_path", lambda: project)   # the preview window is "installed"
    for key in ("MOBIX_VIEW", "MOBIX_HOST", "MOBIX_PORT", "MOBIX_WINDOW"):
        monkeypatch.delenv(key, raising=False)
    assert main(["runserver", "--phone"]) == 0
    import os

    out = capsys.readouterr().out
    assert started == {"dev": True}
    assert os.environ["MOBIX_VIEW"] == "phone" and os.environ["MOBIX_HOST"] == "0.0.0.0"
    assert os.environ["MOBIX_PORT"] == "8550" and os.environ["MOBIX_WINDOW"] == "1"
    assert ":8550" in out and "█" in out  # address and QR code to scan
    assert "Admin (in your browser): http://127.0.0.1:8000/admin/" in out


def test_login_survives_other_apps_cookies(server):
    """Cookies of every app on 127.0.0.1 reach the admin; odd ones must not break the login."""
    auth.create_user("boss", "tea-garden-42", is_staff=True)
    b = Browser(server)
    b.cookies.update({"theme": '{"dark":true}', "@weird": "1", "spaced": "a b"})
    r, _ = b.login("boss", "tea-garden-42")
    assert r.status == 303 and r.headers["Location"] == "/admin/"
    r, page = b.request("GET", "/admin/")
    assert r.status == 200 and "Note" in page


def test_login_page_needs_no_cookie(server):
    auth.create_user("boss", "tea-garden-42", is_staff=True)
    b = Browser(server)
    r, page = b.request("GET", "/admin/login/")
    assert not b.cookies                      # nothing to lose: the form token is signed, not stored
    r, _ = b.request("POST", "/admin/login/", {"username": "boss", "password": "tea-garden-42",
                                               "csrf": "123.forged"})
    assert r.status == 401
    r, _ = b.request("POST", "/admin/login/", {"username": "boss", "password": "tea-garden-42",
                                               "csrf": b.csrf(page)})
    assert r.status == 303


def test_createsuperuser_like_django(project, monkeypatch, capsys):
    from mobix import term
    from mobix.cli import main

    answers = iter(["", "boss@example.com"])                  # blank username -> suggested name
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers) if "Bypass" not in prompt else "y")
    secrets = iter(["123", "123"])
    monkeypatch.setattr(term, "ask_secret", lambda prompt: next(secrets))
    monkeypatch.setattr("getpass.getuser", lambda: "xudikk")
    assert main(["createsuperuser"]) == 0
    out = capsys.readouterr().out
    assert "Warning:" in out                                  # weak password: a warning, not a refusal
    u = auth.User.objects.get(username="xudikk")
    assert u.is_staff and u.check_password("123")


def test_dashboard_sidebar_and_theme(server):
    auth.create_user("boss", "tea-garden-42", is_staff=True)
    b = Browser(server)
    b.login("boss", "tea-garden-42")
    r, page = b.request("GET", "/admin/")
    assert r.status == 200 and 'class="side"' in page and 'href="/admin/notes_note/"' in page
    assert 'data-theme="auto"' in page and "<svg" in page  # icons are inline, no scripts or CDN
    r, page = b.request("GET", "/admin/notes_note/")
    assert 'class="on"' in page.split('href="/admin/notes_note/"')[1][:20]  # current model is highlighted
    r, _ = b.request("GET", "/admin/theme/?t=dark&next=/admin/notes_note/")
    assert r.status == 303 and r.headers["Location"] == "/admin/notes_note/"
    r, page = b.request("GET", "/admin/")
    assert 'data-theme="dark"' in page
    r, _ = b.request("GET", "/admin/theme/?t=dark&next=https://evil.example/")
    assert r.headers["Location"] == "/admin/"  # no open redirect
    r, css = b.request("GET", "/admin/static/admin.css")
    assert "@media (max-width:920px)" in css and "[data-theme=dark]" in css
