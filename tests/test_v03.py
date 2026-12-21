"""0.3: faster ORM paths, storage, i18n, HTTP client, tabs, background work."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from mobix import _ft as ft
import pytest

from mobix import db, http, i18n, storage
from mobix.app import MobixApp
from mobix.conf import settings

from .test_app import find, texts


@pytest.fixture
def shop(memory_db):
    db.registry.clear()

    class Category(db.Model):
        name = db.CharField(max_length=50)

    class Product(db.Model):
        name = db.CharField(max_length=100, db_index=True)
        price = db.FloatField(default=0)
        category = db.ForeignKey(Category, null=True)

        class Meta:
            indexes = [("category", "price")]

    changes = db.migrate()
    assert "Added index idx_product_name" in changes
    assert "Added index idx_product_category_id_price" in changes
    assert db.migrate() == []  # idempotent
    return Category, Product


def test_atomic_commits_and_rolls_back(shop):
    Category, _ = shop
    with db.atomic():
        Category.objects.create(name="a")
        Category.objects.create(name="b")
    assert Category.objects.count() == 2
    with pytest.raises(RuntimeError):
        with db.atomic():
            Category.objects.create(name="c")
            raise RuntimeError("boom")
    assert Category.objects.count() == 2  # nothing from the failed block
    with db.atomic():
        Category.objects.create(name="d")
        with pytest.raises(ValueError):
            with db.atomic():  # nested: savepoint
                Category.objects.create(name="e")
                raise ValueError
    assert sorted(Category.objects.values_list("name", flat=True)) == ["a", "b", "d"]


def test_bulk_create_select_related_values_list(shop):
    Category, Product = shop
    cats = Category.objects.bulk_create([Category(name=f"C{i}") for i in range(3)])
    assert [c.pk for c in cats] == [1, 2, 3]
    Product.objects.bulk_create([Product(name=f"P{i}", price=i, category=cats[i % 3]) for i in range(1200)])
    assert Product.objects.count() == 1200
    assert Product.objects.get(name="P1199").pk == 1200
    rows = list(Product.objects.select_related("category").order_by("pk")[:6])
    assert [p.category.name for p in rows] == ["C0", "C1", "C2", "C0", "C1", "C2"]
    assert Product.objects.filter(price__lt=3).order_by("price").values_list("name", "price") == [
        ("P0", 0.0), ("P1", 1.0), ("P2", 2.0)]
    assert Product.objects.filter(name="nope").exists() is False
    assert Product.objects.filter(name="P5").exists() is True
    with pytest.raises(ValueError):
        Product.objects.select_related("name")


def test_storage(memory_db):
    storage.set("theme", "dark")
    storage.set("onboarding", {"done": True, "step": 3})
    assert storage.get("theme") == "dark"
    assert storage.get("onboarding")["step"] == 3
    storage.set("theme", "light")
    assert storage.get("theme") == "light"
    storage.delete("theme")
    assert storage.get("theme", "system") == "system"
    assert storage.all() == {"onboarding": {"done": True, "step": 3}}


def test_i18n(project):
    i18n.reset()
    assert i18n._("Notes") == "Notes"
    i18n.activate("uz")
    assert i18n._("Notes") == "Eslatmalar"
    assert i18n._("{left} of {total} left", left=1, total=4) == "4 tadan 1 tasi qoldi"
    assert i18n._("Not translated yet") == "Not translated yet"
    i18n.reset()
    assert i18n.get_language() == "uz"  # remembered on the device
    i18n.activate("en")


def test_language_switch_and_tabs(project, fake_page):
    i18n.reset()
    settings.configure(NAV_STYLE="material")     # Flutter's NavigationBar instead of the pill bar
    try:
        _language_switch_and_tabs(fake_page)
    finally:
        settings._overrides.pop("NAV_STYLE", None)


def _language_switch_and_tabs(fake_page):
    app = MobixApp(fake_page, dev=True)
    app.start()
    home = fake_page.views[-1]
    bar = home.navigation_bar
    assert [d.label for d in bar.destinations] == ["Notes", "About"] and bar.selected_index == 0
    e = type("E", (), {"control": bar})()
    bar.selected_index = 1
    bar.on_change(e)  # tap "About"
    assert [v.route for v in fake_page.views] == ["/about"]  # tabs replace, no back stack
    about = fake_page.views[-1]
    assert about.navigation_bar.selected_index == 1
    dd = find(about, ft.Dropdown)[0]
    dd.value = "uz"
    dd.on_select(type("E", (), {"control": dd})())
    assert fake_page.views[-1].appbar.title.value == "Ilova haqida"
    i18n.activate("en")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"path": self.path, "ua": self.headers.get("User-Agent")}).encode()
        self.send_response(200 if self.path.startswith("/ok") else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(201)
        self.end_headers()
        self.wfile.write(json.dumps({"got": data}).encode())


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_http_client(server):
    with pytest.raises(http.NetworkError, match="https"):
        http.Client(server).get("/ok")  # plain http refused by default
    api = http.Client(server, allow_http=True)
    r = api.get("/ok", params={"q": "a b"})
    assert r.ok and r.json() == {"path": "/ok?q=a+b", "ua": "mobix"}
    assert api.post("/items", json={"title": "x"}).status == 201
    missing = api.get("/missing")
    assert missing.status == 404
    with pytest.raises(http.HTTPError):
        missing.raise_for_status()
    with pytest.raises(http.NetworkError):
        http.Client("https://127.0.0.1:1", timeout=2).get("/")


def test_background_work(project, fake_page):
    app = MobixApp(fake_page, dev=True)
    results = []
    app.background(lambda: 21 * 2, then=results.append)
    app.background(lambda: 1 / 0, error=lambda exc: results.append(type(exc).__name__))
    app.background(lambda: 1 / 0)  # default: a toast
    assert results == [42, "ZeroDivisionError"]
    assert fake_page.dialogs and "Error" in fake_page.dialogs[-1].content.value


def test_builtin_screens_default_english_and_translate(project, fake_page):
    from mobix import forms, security

    i18n.reset()
    assert i18n.get_language() == "en" and set(i18n.available()) >= {"en", "uz", "ru"}
    app = MobixApp(fake_page, dev=True)
    app.navigate("login", replace=True)
    assert fake_page.views[-1].appbar.title.value == "Log in"
    labels = [c.label for c in find(fake_page.views[-1], ft.TextField)]
    assert labels == ["Username", "Password"]

    for lang, title, label, err, pw in [
        ("uz", "Kirish", "Foydalanuvchi nomi", "Bu maydon to'ldirilishi shart.", "Faqat raqamlardan foydalanmang."),
        ("ru", "Войти", "Имя пользователя", "Это поле обязательно.", "Не используйте только цифры."),
    ]:
        i18n.activate(lang)
        app.rerender_all()
        view = fake_page.views[-1]
        assert view.appbar.title.value == title
        assert find(view, ft.TextField)[0].label == label
        f = forms.Form.__class__("F", (forms.Form,), {"x": forms.CharField()})()
        assert not f.is_valid() and f.errors["x"] == err
        assert pw in security.validate_password("12345678")
    i18n.activate("en")


def test_builtin_catalogs_complete():
    import json
    import os

    base = os.path.join(os.path.dirname(i18n.__file__), "locale")
    uz = json.load(open(os.path.join(base, "uz.json"), encoding="utf-8"))
    ru = json.load(open(os.path.join(base, "ru.json"), encoding="utf-8"))
    assert set(uz) == set(ru) and len(uz) >= 50
    for key in uz:  # placeholders survive translation
        import re

        assert set(re.findall(r"\{\w+\}", key)) == set(re.findall(r"\{\w+\}", uz[key])) == set(re.findall(r"\{\w+\}", ru[key]))
