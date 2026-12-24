"""Every `mobix new --template` project starts, renders each screen and does its main job."""

import sys

from mobix import _ft as ft
import pytest

from mobix import db, i18n
from mobix.app import MobixApp
from mobix.conf import settings
from mobix.scaffold import TEMPLATES, create_app, create_project

from .test_app import find, texts

from .conftest import open_project, purge_modules


@pytest.fixture
def make_project(tmp_path, monkeypatch):
    def make(template):
        path = create_project("demo", directory=str(tmp_path / template), template=template)
        open_project(path, monkeypatch)
        i18n.reset()
        return path

    yield make
    purge_modules(tmp_path)
    db.registry.clear()
    db.connection.close()
    settings.reload()
    i18n.reset()


def errors_on(page):
    return [v for v in page.views if v.appbar and v.appbar.bgcolor == ft.Colors.RED_700]


@pytest.mark.parametrize("template", list(TEMPLATES))
def test_every_screen_renders(make_project, fake_page, template):
    make_project(template)
    app = MobixApp(fake_page, dev=True)
    app.start()
    named = [r for r in app.router.patterns if "<" not in r.pattern]
    for route in named:
        app.navigate(route.pattern, replace=True)
        assert not errors_on(fake_page), (template, route.pattern, texts(fake_page.views[-1]))
    for lang in ("uz", "ru"):  # translations load and nothing breaks
        i18n.activate(lang)
        app.rerender_all()
        assert not errors_on(fake_page)
    i18n.activate("en")


def test_todo(make_project, fake_page):
    make_project("todo")
    app = MobixApp(fake_page, dev=True)
    app.start()
    view = fake_page.views[-1]
    field = find(view, ft.TextField)[0]
    field.value = "Ship Mobix 0.4"
    field.on_submit(None)
    from tasks import models

    task = models.Task.objects.get(title="Ship Mobix 0.4")
    assert task.priority == 2 and "Ship Mobix 0.4" in texts(fake_page.views[-1])
    find(fake_page.views[-1], ft.Checkbox)[0].on_change(type("E", (), {"control": type("C", (), {"value": True})()})())
    app.navigate("active", replace=True)
    assert "Ship Mobix 0.4" not in texts(fake_page.views[-1])
    app.navigate("done", replace=True)
    assert "Ship Mobix 0.4" in texts(fake_page.views[-1])


def test_crud(make_project, fake_page):
    make_project("crud")
    app = MobixApp(fake_page, dev=True)
    app.start()
    app.navigate("contact-new")
    form_view = fake_page.views[-1]
    fields = {c.label: c for c in find(form_view, ft.TextField)}
    fields["Name"].value = "Ali Valiyev"
    fields["Phone"].value = "+998 90 123 45 67"
    fields["Email"].value = "bad"
    find(form_view, ft.FilledButton)[0].on_click(None)
    assert fields["Email"].error == "Enter a valid email address."
    fields["Email"].value = "ali@example.com"
    find(form_view, ft.FilledButton)[0].on_click(None)
    assert len(fake_page.views) == 1 and "Ali Valiyev" in texts(fake_page.views[-1])
    app.navigate("contacts", replace=True, q="998")
    assert "Ali Valiyev" in texts(fake_page.views[-1])
    app.navigate("contacts", replace=True, q="nobody")
    assert "Ali Valiyev" not in texts(fake_page.views[-1])


def tap(view, label):
    """Press the Pressable (ui.Button, ui.ListItem...) that shows ``label``."""
    for g in find(view, ft.GestureDetector):
        if g.on_tap and label in texts(g):
            g.on_tap(None)
            return
    raise AssertionError(f"nothing to tap with {label!r} in {texts(view)}")


def test_shop(make_project, fake_page):
    make_project("shop")
    app = MobixApp(fake_page, dev=True)
    app.start()
    from shop import models

    assert models.Product.objects.count() == 8  # seeded on first start
    assert models.Product._meta.table == "shop_product"   # app tables are named after the app, like Django
    adds = [g for g in find(fake_page.views[-1], ft.GestureDetector)
            if find(g, ft.Icon) and find(g, ft.Icon)[0].icon == ft.Icons.ADD_ROUNDED]
    adds[0].on_tap(None)
    adds[0].on_tap(None)
    assert models.CartItem.objects.first().quantity == 2
    app.navigate("cart", replace=True)
    cart = fake_page.views[-1]
    assert "Total" in texts(cart) and "$598" in texts(cart)
    tap(cart, "Checkout")  # without an account -> login
    assert fake_page.views[-1].appbar.title.value == "Log in"
    from mobix import auth

    app.user = auth.create_user("buyer", "tea-garden-42")
    app.navigate("cart", replace=True)
    tap(fake_page.views[-1], "Checkout")
    order = models.Order.objects.first()
    assert order.user_id == app.user.pk and order.items[0]["quantity"] == 2
    assert models.CartItem.objects.count() == 0
    assert fake_page.views[-1].route.startswith("/orders")
    app.navigate("product", pk=3)
    tap(fake_page.views[-1], "Add to cart")
    assert models.CartItem.objects.get(product=3).quantity == 1


def test_chat(make_project, fake_page, monkeypatch):
    path = make_project("chat")
    assert 'CHAT_API_URL = ""' in (path / "demo" / "settings.py").read_text()
    app = MobixApp(fake_page, dev=True)
    app.start()
    from chat import models, views

    monkeypatch.setattr(views.time, "sleep", lambda s: None)  # no waiting in tests
    assert "Mobix Bot" in texts(fake_page.views[-1])          # the chats list, seeded
    app.navigate("chat", pk=1)                                 # the demo bot's chat
    field = find(fake_page.views[-1], ft.TextField)[0]
    field.value = "salom"
    field.on_submit(None)  # FakePage runs background work inline
    msgs = list(models.Message.objects.filter(contact=1))
    assert [m.mine for m in msgs] == [False, True, False]
    assert msgs[-1].text == "Hello! How can I help?"
    assert "typing" not in fake_page.views[-1].route          # the typing dots are gone again


def test_startapp(make_project, fake_page, capsys):
    path = make_project("blank")
    from mobix.cli import main

    assert main(["startapp", "contacts"]) == 0
    out = capsys.readouterr().out
    assert 'Added "contacts" to INSTALLED_APPS' in out and 'include("contacts.urls")' in out
    settings_text = (path / "demo" / "settings.py").read_text()
    assert '    "home",\n    "contacts",\n]' in settings_text           # one app per line, like Django
    assert 'path("contacts/", include("contacts.urls")),' in (path / "demo" / "urls.py").read_text()
    for f in ("__init__.py", "admin.py", "apps.py", "models.py", "tests.py", "urls.py", "views.py"):
        assert (path / "contacts" / f).exists(), f
    assert "@admin.register(ContactsItem)" in (path / "contacts" / "admin.py").read_text()
    assert main(["startapp", "contacts"]) == 1  # exists
    assert main(["startapp", "class"]) == 1  # keyword
    assert main(["startapp", "json"]) == 1  # clashes with a module

    settings.reload()
    app = MobixApp(fake_page, dev=True)
    app.navigate("contacts:index", replace=True)
    view = fake_page.views[-1]
    assert view.appbar.title.value == "Contacts" and not errors_on(fake_page)
    field = find(view, ft.TextField)[0]
    field.value = "First"
    field.on_submit(None)
    item_model = db.registry["contacts_contactsitem"]  # app tables get the app's name
    assert item_model.objects.get(name="First")
    from mobix import admin

    assert "contacts_contactsitem" in admin.site
    # hot reload picks up edits inside the app package too
    views_py = path / "contacts" / "views.py"
    views_py.write_text(views_py.read_text().replace('title="Contacts"', 'title="People"'))
    app.reload_code()
    assert fake_page.views[-1].appbar.title.value == "People"


def test_unknown_template(tmp_path):
    with pytest.raises(ValueError, match="Unknown template"):
        create_project("x", directory=str(tmp_path / "x"), template="nope")


def test_create_app_rejects_bad_names(tmp_path):
    project = create_project("x", directory=str(tmp_path / "x"))
    for bad in ("Shop", "1shop", "my-app", "models", "mobix"):
        with pytest.raises(ValueError):
            create_app(project, bad)


@pytest.mark.parametrize("device", ["pixel7", "iphone15"])
def test_phone_frame(make_project, fake_page, monkeypatch, device):
    from mobix.device import DEVICES

    monkeypatch.setenv("MOBIX_DEVICE", device)
    make_project("shop")
    app = MobixApp(fake_page, dev=True)
    d = DEVICES[device]
    assert fake_page.window.frameless and fake_page.window.width == round((d.width + 2 * d.bezel) * app.frame.zoom)
    app.start()
    assert len(fake_page.views) == 1
    outer = fake_page.views[0]
    body = app.frame._scaler.content
    assert body.border_radius == d.corner + d.bezel  # rounded phone, not a box
    pagelets = find(outer, ft.Pagelet)
    assert pagelets and (pagelets[0].navigation_bar or pagelets[0].bottom_appbar) is not None
    root, home_layer = outer, app.frame.layers[0][1]
    app.navigate("product", pk=1)  # deeper screen: same phone body, a second layer slides in on top
    assert len(fake_page.views) == 1 and fake_page.views[0] is root and len(app.stack) == 2
    assert app.frame.layers[0][1] is home_layer  # the screen below stays as it was
    top = app.frame.layers[1][1]
    assert top.offset.x == 0 and home_layer.offset.x < 0  # slid in; the one below moved left a little
    bar = find(top, ft.Pagelet)[0].appbar
    assert bar.leading.icon == ft.Icons.ARROW_BACK
    bar.leading.on_click(None)
    assert len(app.stack) == 1 and fake_page.views[0] is root
    assert len(app.frame.screens.controls) == 1 and app.frame.screens.controls[0] is home_layer and home_layer.offset.x == 0
    app.refresh()  # data changed: redrawn in place, nothing closes or opens
    assert fake_page.views[0] is root and app.frame.layers[0][1] is home_layer
    app.navigate("product", pk=1)
    app.frame._on_key(type("K", (), {"key": "Escape"})())  # Esc = Android back
    assert len(app.stack) == 1


def test_migrate_command_includes_apps(make_project, capsys):
    make_project("blank")
    from mobix.cli import main

    assert main(["startapp", "blog"]) == 0
    settings.reload()
    db.connection.use(":memory:")
    capsys.readouterr()
    assert main(["migrate"]) == 0
    out = capsys.readouterr().out
    assert "Created table blog_blogitem" in out and "Created table auth_user" in out
    sys.modules.pop("blog", None)
    for m in ("blog.models", "blog.views", "blog.urls"):
        sys.modules.pop(m, None)


def test_navigation_keeps_pages_alive(make_project, fake_page):
    """Tabs, refresh and hot reload change a page in place; only a real push opens a new page."""
    make_project("todo")
    app = MobixApp(fake_page)
    app.start()
    home = fake_page.views[0]
    app.refresh()
    assert (len(fake_page.views) == 1 and fake_page.views[0] is home)                     # same page object: Flutter redraws, no transition
    tabs = home.bottom_appbar.content                    # Mobix's pill bar (theme "clean")
    tabs._tap(1)                                         # switch tab
    assert (len(fake_page.views) == 1 and fake_page.views[0] is home) and len(app.stack) == 1
    assert home.bottom_appbar.content is tabs and tabs.selected == 1   # the same bar: the pill slides
    app.rerender_all()                                   # what a hot reload does
    assert (len(fake_page.views) == 1 and fake_page.views[0] is home)
    app.navigate("/login")
    assert fake_page.views[0] is home and len(fake_page.views) == 2
    app.back()
    assert (len(fake_page.views) == 1 and fake_page.views[0] is home)


def test_preview_fits_small_screens(make_project, fake_page, monkeypatch, tmp_path):
    from mobix import device

    monkeypatch.setattr(device, "ZOOM_FILE", str(tmp_path / "preview.json"))
    monkeypatch.setenv("MOBIX_DEVICE", "pixel7")
    monkeypatch.setenv("MOBIX_SCREEN_HEIGHT", "720")          # a small laptop: 768 px minus the taskbar
    make_project("notes")
    app = MobixApp(fake_page, dev=True)
    app.start()
    assert fake_page.window.height <= 720 - 16 and app.frame.zoom < 1
    assert app.frame._scaler.scale.scale == app.frame.zoom    # drawn smaller, laid out at 412 x 915
    key = lambda k: type("K", (), {"key": k, "ctrl": True, "meta": False})()
    before = app.frame.zoom
    app.frame._on_key(key("-"))
    assert app.frame.zoom == round(before - 0.1, 2) and fake_page.window.height < 720
    assert (tmp_path / "preview.json").exists()               # remembered for next time
    app.frame._on_key(key("0"))
    assert app.frame.zoom == before                           # fit to the screen again
    monkeypatch.setenv("MOBIX_SCREEN_HEIGHT", "1400")
    assert device.fit_zoom(device.DEVICES["pixel7"], 1400) == 1.0   # big screens: real size


def test_finance_delete_all_transactions(make_project, fake_page):
    """0.7.1: "Delete all transactions" re-ran the sample data on the next home screen -> IntegrityError."""
    make_project("finance")
    app = MobixApp(fake_page, dev=True)
    app.start()
    from wallet import models

    assert models.Transaction.objects.count() == 14 and models.Budget.objects.count() == 4
    app.navigate("settings", replace=True)
    tap(fake_page.views[-1], "Delete all transactions")
    assert models.Transaction.objects.count() == 0
    for route in ("home", "transactions", "stats", "settings", "home"):
        app.navigate(route, replace=True)
        assert not errors_on(fake_page), (route, texts(fake_page.views[-1]))
    assert models.Transaction.objects.count() == 0       # the sample data does not come back
    assert models.Budget.objects.count() == 4             # budgets are kept


def test_finance_app_from_before_the_seed_flag(make_project, fake_page):
    """A phone that ran 0.7.1 and deleted its transactions: budgets exist, no flag yet."""
    make_project("finance")
    from mobix import storage
    from wallet import models

    db.migrate()
    models.Budget.objects.create(category="Food", limit=300)
    app = MobixApp(fake_page, dev=True)
    app.start()
    assert not errors_on(fake_page), texts(fake_page.views[-1])
    assert models.Transaction.objects.count() == 0 and storage.get(models.SEEDED) is True


@pytest.mark.parametrize("template,app_name,emptied", [
    ("news", "news", ["Article"]),
    ("chat", "chat", ["Message", "Contact"]),
    ("shop", "shop", ["CartItem", "Product", "Category"]),
])
def test_sample_data_is_added_only_once(make_project, fake_page, template, app_name, emptied):
    make_project(template)
    app = MobixApp(fake_page, dev=True)
    app.start()
    models = sys.modules[f"{app_name}.models"]
    for name in emptied:
        getattr(models, name).objects.all().delete()
    app.rerender_all()
    assert not errors_on(fake_page), texts(fake_page.views[-1])
    assert all(getattr(models, name).objects.count() == 0 for name in emptied)


@pytest.mark.parametrize("template,setting", [("chat", "Clear all chats"), ("finance", "Delete all transactions")])
def test_bulk_delete_then_every_screen(make_project, fake_page, template, setting):
    """After a "delete all" button every screen still opens (no sample data, no errors)."""
    make_project(template)
    app = MobixApp(fake_page, dev=True)
    app.start()
    app.navigate("settings", replace=True)
    tap(fake_page.views[-1], setting)
    named = [r for r in app.router.patterns if "<" not in r.pattern]
    for _ in range(2):
        for route in named:
            app.navigate(route.pattern, replace=True)
            assert not errors_on(fake_page), (route.pattern, texts(fake_page.views[-1]))


def test_todo_clear_done(make_project, fake_page):
    make_project("todo")
    app = MobixApp(fake_page, dev=True)
    app.start()
    from tasks import models

    models.Task.objects.create(title="old", done=True)
    app.refresh()
    buttons = [b for b in fake_page.views[-1].appbar.actions if getattr(b, "tooltip", None) == "Clear done"]
    buttons[0].on_click(None)
    assert not models.Task.objects.filter(done=True).exists() and not errors_on(fake_page)


def test_chat_bot_answers_any_message(make_project, fake_page, monkeypatch):
    """0.7.2: _("You said: {text}", text=...) clashed with gettext's own argument: the bot failed on most messages."""
    make_project("chat")
    app = MobixApp(fake_page, dev=True)
    app.start()
    from chat import models, views

    monkeypatch.setattr(views.time, "sleep", lambda s: None)
    app.navigate("chat", pk=1)
    field = find(fake_page.views[-1], ft.TextField)[0]
    field.value = "the weather is nice"
    field.on_submit(None)
    assert list(models.Message.objects.filter(contact=1))[-1].text == "You said: the weather is nice"
    from mobix.i18n import gettext
    assert gettext("{text}!", text="hi") == "hi!"
